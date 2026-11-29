document.addEventListener("alpine:init", () => {
  Alpine.data("historicalPage", () => ({
    res: null,
    selected: ["GARCH", "GRU", "GRU-FIAPARCH"],
    preset: "all",
    start: "",
    end: "",
    bounds: ["", ""],

    get minMae() { return this.res ? Math.min(...this.res.errors.map((r) => r.MAE)) : null; },

    async init() { await this.load(); },

    setPreset(p) {
      this.preset = p;
      if (p === "all") { this.start = ""; this.end = ""; }
      else {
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
        this.bounds = [res.test_start, res.test_end];
        this.start = res.start;
        this.end = res.end;
        this.$nextTick(() => this.draw());
      } catch (e) { /* toast shown */ }
    },

    draw() {
      const rows = this.res.rows;
      const series = this.res.models.map((m) => ({
        name: m, type: "line", showSymbol: false, data: VRCharts.pairs(rows, m),
        lineStyle: { width: 1.4, color: VR.MODEL_COLORS[m] }, itemStyle: { color: VR.MODEL_COLORS[m] }, z: 2,
      }));
      series.unshift({
        name: "Sigma_Target", type: "line", showSymbol: false, data: VRCharts.pairs(rows, "Sigma_Target"),
        lineStyle: { width: 2.4, color: VR.MODEL_COLORS.Sigma_Target, opacity: .55 }, itemStyle: { color: VR.MODEL_COLORS.Sigma_Target }, z: 1,
      });
      const chart = VRCharts.init(this.$refs.chart);
      chart.setOption(Object.assign(VRCharts.base(), {
        grid: { left: 12, right: 18, top: 40, bottom: 56, containLabel: true },
        legend: { top: 0, left: 0 },
        tooltip: VRCharts.axisTooltip((v) => VR.fmt.pct(v, 3)),
        xAxis: { type: "time", axisLabel: { formatter: VRCharts.dateAxis } },
        yAxis: { type: "value", axisLabel: { formatter: VRCharts.pctAxis(1) } },
        dataZoom: [{ type: "inside" }, { type: "slider", height: 22, bottom: 8 }],
        series,
      }), true);
    },
  }));
});
