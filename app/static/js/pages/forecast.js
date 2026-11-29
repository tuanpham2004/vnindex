document.addEventListener("alpine:init", () => {
  Alpine.data("forecastPage", (validationEnd) => ({
    file: null,
    dragging: false,
    cutoff: "",
    minCutoff: validationEnd,
    maxCutoff: "",
    running: false,
    result: null,
    var_: { model: "GRU", capital: 100000000, confidence: 95 },
    capitalText: VR.fmt.int(100000000),
    varResult: null,
    _varTimer: null,

    get ordered() { return this.result ? VR.MODELS.map((m) => this.result.rows.find((r) => r.Model === m)) : []; },
    get lowest() { return this.ordered.reduce((a, b) => (b.Sigma < a.Sigma ? b : a), this.ordered[0] || {}); },
    get highest() { return this.ordered.reduce((a, b) => (b.Sigma > a.Sigma ? b : a), this.ordered[0] || {}); },

    data: null,
    updating: false,
    stage: "",
    stageKind: "",
    runUrl: "",

    init() { this.loadStatus(); this.run(); },

    async loadStatus() {
      try { this.data = await VR.api.get("/api/data/status", { silent: true }); } catch (e) { /* engine still loading */ }
    },

    setStage(text, kind, url) { this.stage = text; this.stageKind = kind || ""; this.runUrl = url || ""; },

    async afterNewData(res) {
      this.data = res;
      if (res.changed) {
        this.file = null; this.cutoff = ""; this.maxCutoff = "";
        await this.run();
      }
    },

    async sync() {
      this.updating = true;
      try {
        const res = await VR.api.post("/api/data/sync", {});
        this.setStage(res.message, res.changed ? "ok" : "");
        await this.afterNewData(res);
      } catch (e) { this.setStage(e.message, "risk"); }
      finally { this.updating = false; }
    },

    async refresh() {
      this.updating = true;
      this.setStage("Đang gửi yêu cầu tới GitHub Actions…");
      try {
        const start = await VR.api.post("/api/data/refresh", {}, { silent: true });
        const deadline = Date.now() + 20 * 60 * 1000;
        let run = null;
        while (Date.now() < deadline) {
          await new Promise((r) => setTimeout(r, 5000));
          try { run = await VR.api.get("/api/data/refresh/status?since=" + encodeURIComponent(start.since), { silent: true }); }
          catch (e) { continue; }
          if (!run.found || run.status === "queued") this.setStage("Workflow đang chờ máy chạy trên GitHub…", "", start.actions_url);
          else if (run.status !== "completed") this.setStage("GitHub Actions đang lấy và kiểm tra giá mới (thường 2–4 phút)…", "", run.url);
          else break;
        }
        if (!run || run.status !== "completed") { this.setStage("Workflow chạy lâu hơn dự kiến. Bấm “Đồng bộ” sau khi nó hoàn tất.", "", start.actions_url); return; }
        if (run.conclusion !== "success") { this.setStage("Workflow cập nhật thất bại; dữ liệu hiện tại được giữ nguyên.", "risk", run.url); return; }
        if (run.changed === false) { this.setStage("Không có phiên giao dịch mới; dữ liệu đã là mới nhất.", "ok", run.url); return; }
        const isStatic = window.VNRISK && window.VNRISK.static;
        if (isStatic) this.setStage("Đã có giá mới. Đang tính lại 8 mô hình và dựng lại trang web (thường 3–5 phút)…", "", run.url);
        const res = await VR.api.post("/api/data/sync", {});
        this.setStage(res.message + (isStatic ? "" : " Bản deploy cũng đang được làm mới."), "ok", run.url);
        await this.afterNewData(res);
      } catch (e) {
        this.setStage(e.message, "risk");
      } finally {
        this.updating = false;
      }
    },

    onDrop(e) { this.dragging = false; if (e.dataTransfer.files.length) this.onFile(e.dataTransfer.files[0]); },
    onFile(f) {
      if (!f) return;
      if (!/\.(csv|xlsx)$/i.test(f.name)) { VR.toast("Chỉ nhận file .csv hoặc .xlsx (sheet Index)."); return; }
      if (f.size > 5 * 1024 * 1024) { VR.toast("File vượt quá 5 MB."); return; }
      this.file = f;
      this.cutoff = "";      // new data: forecast from the latest uploaded session
      this.maxCutoff = "";
    },
    clearFile() { this.file = null; this.$refs.file.value = ""; this.cutoff = ""; this.maxCutoff = ""; },

    async run() {
      this.running = true;
      const form = new FormData();
      if (this.file) form.append("file", this.file);
      if (this.cutoff) form.append("cutoff", this.cutoff);
      try {
        const res = await VR.api.postForm("/api/forecast", form);
        this.result = res;
        this.cutoff = res.cutoff;
        this.maxCutoff = res.available_end;
        this.$nextTick(() => this.draw());
        this.calcVar();
      } catch (e) {
        /* error toast already shown */
      } finally {
        this.running = false;
      }
    },

    draw() {
      const rows = this.ordered.slice().reverse();
      const chart = VRCharts.init(this.$refs.chart);
      chart.setOption(Object.assign(VRCharts.base(), {
        grid: { left: 12, right: 70, top: 10, bottom: 10, containLabel: true },
        tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, formatter: (p) => `<b>${p[0].name}</b><br>Sigma: ${VR.fmt.pct(p[0].value, 4)}` },
        xAxis: { type: "value", axisLabel: { formatter: VRCharts.pctAxis(1) } },
        yAxis: { type: "category", data: rows.map((r) => r.Model), axisLabel: { color: "#0F172A", fontWeight: 500 } },
        series: [{
          type: "bar", barWidth: "58%",
          data: rows.map((r) => ({ value: r.Sigma, itemStyle: { color: VR.MODEL_COLORS[r.Model], borderRadius: [0, 4, 4, 0] } })),
          label: { show: true, position: "right", formatter: (p) => VR.fmt.pct(p.value, 3), color: "#0F172A", fontSize: 12 },
        }],
      }), true);
    },

    onCapital(e) {
      this.var_.capital = VR.parseVnd(e.target.value);
      this.capitalText = VR.fmt.int(this.var_.capital);
      e.target.value = this.capitalText;
      clearTimeout(this._varTimer);
      this._varTimer = setTimeout(() => this.calcVar(), 250);
    },

    async calcVar() {
      if (!this.result) return;
      const row = this.result.rows.find((r) => r.Model === this.var_.model);
      try {
        const res = await VR.api.post("/api/forecast/var", { sigma: row.Sigma, mu: this.result.mu, capital: this.var_.capital, confidence: this.var_.confidence });
        this.varResult = Object.assign({ sigma: row.Sigma }, res);
      } catch (e) { this.varResult = null; }
    },
  }));
});
