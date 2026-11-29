/* Forecast T+1: one linked dashboard. Selecting a model anywhere highlights it in every panel;
   hovering the history chart "rewinds" the whole page to that cutoff; any panel can be expanded. */
const fcCharts = { models: null, history: null }; // chart objects stay outside Alpine state
const REDUCED = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

function normalizeItem(item, columns) {
  const rows = item.rows.map((r) => {
    if (!Array.isArray(r)) return Object.assign({}, r);
    const o = {};
    columns.forEach((c, i) => { o[c] = r[i]; });
    return o;
  });
  rows.forEach((r) => { r.Family = VR.FAMILY[r.Model]; });
  return { cutoff: item.cutoff, mu: item.mu, rows };
}

document.addEventListener("alpine:init", () => {
  Alpine.data("forecastPage", (validationEnd) => ({
    file: null,
    cutoff: "",
    minCutoff: validationEnd,
    maxCutoff: "",
    running: false,
    current: null,      // forecast at the chosen cutoff
    hist: null,         // { items: [...] } recent cutoffs
    scrub: null,        // cutoff under the cursor in the history chart
    selected: VR.storageGet("vnrisk.fc.model", "GRU"),
    expanded: null,
    meta: null,
    sigmaYear: [],
    var_: { capital: 100000000, confidence: 95 },
    capitalText: VR.fmt.int(100000000),
    data: null,
    updating: false,
    stage: "",
    stageKind: "",
    runUrl: "",

    // ---------- derived state ----------
    get histCount() { return this.hist ? this.hist.items.length : 60; },
    get view() {
      if (this.scrub && this.hist) {
        const it = this.hist.items.find((x) => x.cutoff === this.scrub);
        if (it) return it;
      }
      return this.current;
    },
    get prev() {
      if (!this.view || !this.hist) return null;
      const items = this.hist.items;
      const i = items.findIndex((x) => x.cutoff === this.view.cutoff);
      if (i > 0) return items[i - 1];
      if (i === -1) { const before = items.filter((x) => x.cutoff < this.view.cutoff); return before[before.length - 1] || null; }
      return null;
    },
    get rows() {
      if (!this.view) return [];
      const prev = this.prev ? Object.fromEntries(this.prev.rows.map((r) => [r.Model, r.Sigma])) : null;
      return VR.MODELS.map((m) => {
        const r = Object.assign({}, this.view.rows.find((x) => x.Model === m));
        r.delta = prev && prev[m] !== undefined ? r.Sigma - prev[m] : null;
        return r;
      });
    },
    get stats() {
      const rows = this.rows;
      if (!rows.length) return null;
      const sorted = rows.map((r) => r.Sigma).sort((a, b) => a - b);
      const median = (sorted[3] + sorted[4]) / 2;
      let medianDelta = null;
      if (this.prev) {
        const p = this.prev.rows.map((r) => r.Sigma).sort((a, b) => a - b);
        medianDelta = median - (p[3] + p[4]) / 2;
      }
      let pctile = null, level = "";
      if (this.sigmaYear.length) {
        pctile = Math.round(100 * this.sigmaYear.filter((v) => v <= median).length / this.sigmaYear.length);
        level = pctile >= 67 ? "Cao" : pctile >= 33 ? "Trung bình" : "Thấp";
      }
      const min = rows.reduce((a, b) => (b.Sigma < a.Sigma ? b : a));
      const max = rows.reduce((a, b) => (b.Sigma > a.Sigma ? b : a));
      return { median, medianDelta, min, max, pctile, level };
    },
    get hybrids() { return this.rows.filter((r) => r.Model.startsWith("GRU-")); },
    get hDomain() {
      const v = this.hybrids.flatMap((h) => [h.Baseline, h.Sigma]);
      if (!v.length) return [0, 1];
      const lo = Math.min(...v), hi = Math.max(...v), pad = (hi - lo) * 0.25 || hi * 0.05;
      return [lo - pad, hi + pad];
    },
    hx(v) { const [a, b] = this.hDomain; return Math.max(0, Math.min(100, (100 * (v - a)) / (b - a))); },
    varOf(sigma) {
      // Same expression as calculate_var: q = mu + inv_cdf(1 - confidence) * sigma; VaR = max(0, -capital * expm1(q)).
      if (!this.meta || !this.view) return null;
      const threshold = this.view.mu + this.meta.z[String(this.var_.confidence)] * sigma;
      return { sigma, threshold, var_vnd: Math.max(0, this.var_.capital * -Math.expm1(threshold)) };
    },
    get selVar() {
      const r = this.rows.find((x) => x.Model === this.selected);
      return r ? this.varOf(r.Sigma) : null;
    },
    get varRows() {
      const list = this.rows.map((r) => ({ Model: r.Model, vnd: (this.varOf(r.Sigma) || {}).var_vnd || 0 }));
      const max = Math.max(...list.map((r) => r.vnd), 1);
      return list.map((r) => Object.assign(r, { w: (100 * r.vnd) / max }));
    },
    arrow(d) {
      if (d === null || d === undefined) return "—";
      const v = d * 100;
      if (Math.abs(v) < 0.0005) return "0,000";
      return (v > 0 ? "▲" : "▼") + VR.fmt.num(Math.abs(v), 3);
    },

    // ---------- lifecycle ----------
    async init() {
      this.$watch("scrub", () => this.drawModels());
      this.$watch("var_.confidence", () => {});
      try { this.meta = await VR.api.get("/api/meta"); } catch (e) { /* toast */ }
      this.loadStatus();
      VR.api.get("/api/market?range=1y", { silent: true }).then((m) => {
        this.sigmaYear = m.rows.map((r) => r.sigma_target).filter((v) => v !== null);
      }).catch(() => {});
      await this.run();
    },

    async loadStatus() {
      try { this.data = await VR.api.get("/api/data/status", { silent: true }); } catch (e) { /* engine still loading */ }
    },

    async run() {
      this.running = true;
      const form = new FormData();
      if (this.file) form.append("file", this.file);
      if (this.cutoff) form.append("cutoff", this.cutoff);
      try {
        const res = await VR.api.postForm("/api/forecast", form);
        this.current = normalizeItem({ cutoff: res.cutoff, mu: res.mu, rows: res.rows }, null);
        this.cutoff = res.cutoff;
        this.maxCutoff = res.available_end;
        const inHist = this.hist && this.hist.items.some((x) => x.cutoff === res.cutoff);
        if (!inHist) await this.loadHistory(res.uploaded_sessions ? "" : res.cutoff);
        this.$nextTick(() => { this.drawModels(); this.drawHistory(); });
      } catch (e) { /* toast shown */ }
      finally { this.running = false; }
    },

    async loadHistory(cutoff) {
      try {
        const q = cutoff ? `?n=60&cutoff=${cutoff}` : "?n=60";
        const h = await VR.api.get("/api/forecast/history" + q);
        this.hist = { items: h.items.map((it) => normalizeItem(it, h.columns)) };
      } catch (e) { this.hist = null; }
    },

    latest() { this.scrub = null; },

    select(model) {
      this.selected = model;
      VR.storageSet("vnrisk.fc.model", model);
      this.drawModels();
      this.emphasizeHistory();
    },

    calcVar() { /* derived getters recompute automatically */ },
    onCapital(e) {
      this.var_.capital = VR.parseVnd(e.target.value);
      this.capitalText = VR.fmt.int(this.var_.capital);
      e.target.value = this.capitalText;
    },

    // ---------- expand / collapse a panel (FLIP animation with Motion) ----------
    expand(key) {
      const next = key === null || this.expanded === key ? null : key;
      if (next === this.expanded) return;
      const panels = [...this.$refs.bento.querySelectorAll(".panel")];
      const first = new Map(panels.map((p) => [p, p.getBoundingClientRect()]));
      this.expanded = next;
      this.$nextTick(() => {
        if (window.Motion && !REDUCED) {
          panels.forEach((p) => {
            const a = first.get(p), b = p.getBoundingClientRect();
            const dx = a.left - b.left, dy = a.top - b.top;
            if (Math.abs(dx) + Math.abs(dy) < 1) return;
            Motion.animate(p, { transform: [`translate(${dx}px, ${dy}px)`, "translate(0px, 0px)"] }, { duration: 0.38, ease: [0.2, 0.7, 0.2, 1] });
          });
        }
        const target = next && panels.find((p) => p.dataset.panel === next);
        if (target) target.scrollIntoView({ behavior: REDUCED ? "auto" : "smooth", block: "nearest" });
        setTimeout(() => window.dispatchEvent(new Event("resize")), 420);
      });
    },

    // ---------- charts ----------
    drawModels() {
      if (!this.view || !this.$refs.models) return;
      const rows = this.rows.slice().reverse();
      const st = this.stats;
      let chart = fcCharts.models;
      if (!chart || chart.isDisposed()) { chart = fcCharts.models = VRCharts.init(this.$refs.models); }
      chart.off("click");
      chart.on("click", (p) => { const r = rows[p.dataIndex]; if (r) this.select(r.Model); });
      const sel = this.selected;
      chart.setOption(Object.assign(VRCharts.base(), {
        animationDurationUpdate: REDUCED ? 0 : 250,
        grid: { left: 8, right: 118, top: 18, bottom: 8, containLabel: true },
        tooltip: { trigger: "item", formatter: (p) => { const r = rows[p.dataIndex]; return `<b>${r.Model}</b><br>Sigma: ${VR.fmt.pct(r.Sigma, 4)}<br>Δ: ${this.arrow(r.delta)} điểm %`; } },
        xAxis: { type: "value", min: 0, axisLabel: { formatter: VRCharts.pctAxis(1) } },
        yAxis: { type: "category", data: rows.map((r) => r.Model), axisLabel: { color: "#1D1C1A", fontWeight: (v) => (v === sel ? 700 : 500) },
                 axisTick: { show: false } },
        series: [
          { type: "bar", barWidth: 2, silent: true, data: rows.map((r) => ({ value: r.Sigma, itemStyle: { color: r.Model === sel ? "#1D1C1A" : VR.MODEL_COLORS[r.Model] } })),
            markLine: { symbol: "none", silent: true, data: [{ xAxis: st.median }], lineStyle: { color: "#1D1C1A", type: "dashed", width: 1 },
                        label: { formatter: "trung vị", color: "#5F5C56", fontSize: 10, position: "insideEndTop" } },
            markArea: { silent: true, itemStyle: { color: "rgba(29,28,26,.045)" }, data: [[{ xAxis: st.min.Sigma }, { xAxis: st.max.Sigma }]] } },
          { type: "scatter", data: rows.map((r) => ({ value: [r.Sigma, r.Model],
              symbolSize: r.Model === sel ? 17 : 11,
              itemStyle: { color: VR.MODEL_COLORS[r.Model], borderColor: r.Model === sel ? "#1D1C1A" : "#FBFAF7", borderWidth: r.Model === sel ? 2.5 : 2 } })),
            label: { show: true, position: "right", distance: 8, color: "#1D1C1A", fontSize: 11,
                     formatter: (p) => { const r = rows[p.dataIndex]; return `${VR.fmt.pct(r.Sigma, 3)}  {d|${this.arrow(r.delta)}}`; },
                     rich: { d: { color: "#9A968D", fontSize: 10 } } } },
        ],
      }), false);
    },

    drawHistory() {
      if (!this.hist || !this.$refs.history) return;
      if (fcCharts.history) fcCharts.history.destroy();
      const rows = this.hist.items.map((it) => {
        const o = { Date: it.cutoff };
        it.rows.forEach((r) => { o[r.Model] = r.Sigma; });
        return o;
      });
      const dates = new Set(rows.map((r) => r.Date));
      fcCharts.history = VRTV.create(this.$refs.history, {
        format: "pct", digits: 2, height: 300, title: "Sigma T+1 theo ngày cutoff", filename: "du-bao-theo-thoi-gian",
        // Only a click changes the dashboard (hovering just moves the crosshair: no re-render, no lag).
        onClick: (t) => { if (dates.has(t)) this.scrub = t === (this.current && this.current.cutoff) ? null : t; },
        series: VR.MODELS.map((m) => VRTV.modelSeries(rows, m, { width: 1.6 })),
      });
      this.emphasizeHistory();
    },

    emphasizeHistory() {
      const h = fcCharts.history;
      if (!h) return;
      h.rest = null;
      Object.entries(h.series).forEach(([id, api]) => api.applyOptions({ lineWidth: id === this.selected ? 3.2 : 1.6 }));
    },

    // ---------- price update (GitHub Actions) ----------
    setStage(text, kind, url) { this.stage = text; this.stageKind = kind || ""; this.runUrl = url || ""; },

    async afterNewData(res) {
      this.data = res;
      if (res.changed) {
        this.file = null; this.cutoff = ""; this.maxCutoff = ""; this.hist = null;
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
          else if (run.status !== "completed") this.setStage("GitHub Actions đang lấy và kiểm tra giá mới (thường 1–3 phút)…", "", run.url);
          else break;
        }
        if (!run || run.status !== "completed") { this.setStage("Workflow chạy lâu hơn dự kiến. Tải lại trang sau ít phút.", "", start.actions_url); return; }
        if (run.conclusion !== "success") { this.setStage("Workflow cập nhật thất bại; dữ liệu hiện tại được giữ nguyên.", "risk", run.url); return; }
        if (run.changed === false) { this.setStage("Không có phiên giao dịch mới; dữ liệu đã là mới nhất.", "ok", run.url); return; }
        const isStatic = window.VNRISK && window.VNRISK.static;
        if (isStatic) this.setStage("Đã có giá mới. Đang tính lại 8 mô hình và dựng lại trang web (thường 3–5 phút)…", "", run.url);
        const res = await VR.api.post("/api/data/sync", {});
        this.setStage(res.message, "ok", run.url);
        await this.afterNewData(res);
      } catch (e) {
        this.setStage(e.message, "risk");
      } finally {
        this.updating = false;
      }
    },

    onFile(f) {
      if (!f) return;
      if (!/\.(csv|xlsx)$/i.test(f.name)) { VR.toast("Chỉ nhận file .csv hoặc .xlsx (sheet Index)."); return; }
      if (f.size > 5 * 1024 * 1024) { VR.toast("File vượt quá 5 MB."); return; }
      this.file = f;
      this.cutoff = "";
      this.maxCutoff = "";
      this.run();
    },
    clearFile() { this.file = null; if (this.$refs.file) this.$refs.file.value = ""; this.cutoff = ""; this.maxCutoff = ""; this.run(); },
  }));
});
