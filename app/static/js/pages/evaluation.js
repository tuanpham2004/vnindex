document.addEventListener("alpine:init", () => {
  Alpine.data("evaluationPage", () => ({
    tab: VR.storageGet("vnrisk.eval.tab", "errors"),
    split: "Test",
    metric: "MSE",
    confidence: 99,
    ev: null,

    get view() {
      if (!this.ev) return [];
      return this.ev.scores.filter((r) => r.Set === this.split).sort((a, b) => a[this.metric] - b[this.metric]);
    },
    get backtest() {
      if (!this.ev) return [];
      const alpha = (100 - this.confidence) / 100;
      return VR.MODELS.map((m) => this.ev.backtest.find((r) => r.Model === m && Math.abs(r.alpha - alpha) < 1e-9)).filter(Boolean);
    },
    get dmCsv() {
      if (!this.ev || !this.ev.dm.length) return "#";
      const cols = Object.keys(this.ev.dm[0]);
      const lines = [cols.join(",")].concat(this.ev.dm.map((r) => cols.map((c) => r[c]).join(",")));
      return "data:text/csv;charset=utf-8," + encodeURIComponent("﻿" + lines.join("\n"));
    },
    minOf(key) { return Math.min(...this.view.map((r) => r[key])); },

    async init() {
      this.ev = await VR.api.get("/api/evaluation");
      this.$nextTick(() => this.drawErrors());
    },

    show(tab) {
      this.tab = tab;
      VR.storageSet("vnrisk.eval.tab", tab);
      if (tab === "errors") this.$nextTick(() => this.drawErrors());
    },

    drawErrors() {
      if (!this.ev || this.tab !== "errors") return;
      const rows = this.view.slice().reverse();
      const isMse = this.metric === "MSE";
      const f = (v) => (isMse ? VR.fmt.sci(v, 3) : VR.fmt.pct(v, 3));
      const chart = VRCharts.init(this.$refs.errChart);
      chart.setOption(Object.assign(VRCharts.base(), {
        grid: { left: 12, right: 100, top: 10, bottom: 10, containLabel: true },
        tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, formatter: (p) => `<b>${p[0].name}</b><br>${this.metric}: ${f(p[0].value)}` },
        xAxis: { type: "value", axisLabel: { formatter: (v) => (isMse ? (v * 1e5).toLocaleString("vi-VN", { maximumFractionDigits: 1 }) + "e-5" : VR.fmt.pct(v, 2)) } },
        yAxis: { type: "category", data: rows.map((r) => r.Model), axisLabel: { color: "#1D1C1A", fontWeight: 500 } },
        series: [{
          type: "bar", barWidth: "58%",
          data: rows.map((r) => ({ value: r[this.metric], itemStyle: { color: VR.MODEL_COLORS[r.Model], borderRadius: [0, 4, 4, 0] } })),
          label: { show: true, position: "right", formatter: (p) => f(p.value), color: "#1D1C1A", fontSize: 12 },
        }],
      }), true);
    },
  }));
});
