let ovChart = null; // kept outside Alpine state (no reactive proxy around chart objects)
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
      if (ovChart) ovChart.destroy();
      ovChart = VRTV.create(this.$refs.chart, {
        format: "index", height: 300, ranges: true, title: "Diễn biến VN-Index 12 tháng", filename: "vnindex-12-thang",
        series: [{ id: "vni", name: "VN-Index", type: "area", color: VRTV.INK, width: 2, data: VRTV.points(rows, "VN_Index") }],
      });
    },
  }));
});
