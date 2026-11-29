document.addEventListener("alpine:init", () => {
  Alpine.data("overviewPage", () => ({
    meta: null,
    ov: null,
    async init() {
      const [meta, ov] = await Promise.all([VR.api.get("/api/meta"), VR.api.get("/api/overview")]);
      this.meta = meta;
      this.ov = ov;
      this.$nextTick(() => this.draw(ov.series));
    },
    draw(rows) {
      const chart = VRCharts.init(this.$refs.chart);
      chart.setOption(Object.assign(VRCharts.base(), {
        tooltip: VRCharts.axisTooltip((v) => VR.fmt.num(v, 2)),
        xAxis: { type: "time", axisLabel: { formatter: VRCharts.dateAxis } },
        yAxis: { type: "value", scale: true, axisLabel: { formatter: (v) => VR.fmt.int(v) } },
        series: [{
          name: "VN-Index", type: "line", showSymbol: false, data: VRCharts.pairs(rows, "VN_Index"),
          lineStyle: { width: 2, color: "#1E4E8C" },
          areaStyle: { color: "rgba(30,78,140,.07)" },
        }],
      }));
    },
  }));
});
