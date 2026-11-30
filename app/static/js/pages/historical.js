let histChart = null; // outside Alpine state
document.addEventListener("alpine:init", () => {
  Alpine.data("historicalPage", () => ({
    res: null,
    selected: ["GARCH", "GRU", "GRU-FIAPARCH"],
    preset: "all",
    start: "",
    end: "",
    bounds: ["", ""],

    get liveCount() { return this.res ? this.res.live_sessions : 0; },

    get minMae() { return this.res ? Math.min(...this.res.errors.map((r) => r.MAE)) : null; },

    async init() { await this.load(); },

    setPreset(p) {
      this.preset = p;
      if (p === "all") { this.start = ""; this.end = ""; }
      else if (p === "test") { this.start = this.res.test_start; this.end = this.res.test_end; }
      else if (p === "live") {
        if (!this.res.live_start) { VR.toast("Chưa có phiên nào sau tập Test.", "info"); this.preset = "all"; return; }
        this.start = this.res.live_start; this.end = this.res.data_end;
      } else {
        const end = new Date(this.bounds[1] + "T00:00:00");
        end.setMonth(end.getMonth() - (p === "6m" ? 6 : 3));
        this.start = end.toISOString().slice(0, 10);
        this.end = this.bounds[1];
      }
      this.load();
    },

    toggle(m) {
      if (this.selected.includes(m)) {
        if (this.selected.length === 1) { VR.toast("Cần chọn ít nhất một mô hình.", "info"); return; }
        this.selected = this.selected.filter((x) => x !== m);
      } else {
        this.selected = VR.MODELS.filter((x) => x === m || this.selected.includes(x));
      }
      this.load();
    },

    async load() {
      const q = new URLSearchParams({ models: this.selected.join(",") });
      if (this.start) q.set("start", this.start);
      if (this.end) q.set("end", this.end);
      try {
        const res = await VR.api.get("/api/historical?" + q.toString());
        this.res = res;
        this.bounds = [res.data_start, res.data_end];
        this.start = res.start;
        this.end = res.end;
        this.$nextTick(() => this.draw());
      } catch (e) { /* toast shown */ }
    },

    draw() {
      if (histChart) histChart.destroy();
      const rows = this.res.rows;
      // Arrow on the first session after the thesis Test set (when it is inside the window).
      const live = this.res.live_start;
      const markers = live && rows.some((r) => r.Date === live)
        ? [{ time: live, position: "aboveBar", color: "#1D1C1A", shape: "arrowDown", text: "Sau Test" }] : [];
      histChart = VRTV.create(this.$refs.chart, {
        format: "pct", digits: 2, height: 440, ranges: true, initialMonths: 3, title: "Sigma dự báo và Sigma_Target", filename: "du-bao-lich-su",
        series: [VRTV.modelSeries(rows, "Sigma_Target", { name: "Sigma_Target", width: 1.6, color: "rgba(29,28,26,.5)", markers })]
          .concat(this.res.models.map((m) => VRTV.modelSeries(rows, m))),
      });
    },
  }));
});
