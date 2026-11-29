document.addEventListener("alpine:init", () => {
  Alpine.data("marketPage", () => ({
    range: VR.storageGet("vnrisk.market.range", "1y"),
    rows: [],
    last: null,
    change: null,
    period: "",
    init() { this.load(this.range); },
    async load(range) {
      this.range = range;
      VR.storageSet("vnrisk.market.range", range);
      const res = await VR.api.get(`/api/market?range=${range}`);
      this.rows = res.rows;
      this.last = res.rows[res.rows.length - 1];
      this.change = this.last.VN_Index / res.rows[0].VN_Index - 1;
      this.period = res.period;
      this.$nextTick(() => this.draw());
    },
    draw() {
      const rows = this.rows;
      const group = "market";
      const xAxis = { type: "time", axisLabel: { formatter: VRCharts.dateAxis } };
      const zoom = [{ type: "inside" }];
      const price = VRCharts.init(this.$refs.price, group);
      price.setOption(Object.assign(VRCharts.base(), {
        grid: { left: 12, right: 18, top: 20, bottom: 56, containLabel: true },
        tooltip: VRCharts.axisTooltip((v) => VR.fmt.num(v, 2)),
        xAxis, yAxis: { type: "value", scale: true, axisLabel: { formatter: (v) => VR.fmt.int(v) } },
        dataZoom: [{ type: "inside" }, { type: "slider", height: 22, bottom: 8 }],
        series: [{ name: "VN-Index", type: "line", showSymbol: false, data: VRCharts.pairs(rows, "VN_Index"), lineStyle: { width: 1.8, color: "#1E4E8C" }, areaStyle: { color: "rgba(30,78,140,.06)" } }],
      }), true);
      const volume = VRCharts.init(this.$refs.volume, group);
      volume.setOption(Object.assign(VRCharts.base(), {
        tooltip: VRCharts.axisTooltip((v) => VR.fmt.num(v / 1e6, 1) + " triệu"),
        xAxis, yAxis: { type: "value", axisLabel: { formatter: (v) => VR.fmt.int(v / 1e6) + "M" } }, dataZoom: zoom,
        series: [{ name: "Khối lượng", type: "bar", data: VRCharts.pairs(rows, "Volume"), itemStyle: { color: "#7FB3E0" }, large: true }],
      }), true);
      const ret = VRCharts.init(this.$refs.ret, group);
      ret.setOption(Object.assign(VRCharts.base(), {
        tooltip: VRCharts.axisTooltip((v) => VR.fmt.pct(v, 2)),
        xAxis, yAxis: { type: "value", axisLabel: { formatter: VRCharts.pctAxis(0) } }, dataZoom: zoom,
        series: [{ name: "Lợi suất log", type: "line", showSymbol: false, data: VRCharts.pairs(rows, "r"), lineStyle: { width: 1, color: "#64748B" } }],
      }), true);
      const sigma = VRCharts.init(this.$refs.sigma, group);
      sigma.setOption(Object.assign(VRCharts.base(), {
        tooltip: VRCharts.axisTooltip((v) => VR.fmt.pct(v, 2)),
        xAxis, yAxis: { type: "value", axisLabel: { formatter: VRCharts.pctAxis(1) } }, dataZoom: zoom,
        series: [{ name: "Sigma_Target", type: "line", showSymbol: false, data: VRCharts.pairs(rows, "sigma_target"), lineStyle: { width: 1.4, color: "#334155" } }],
      }), true);
      VRCharts.connect(group);
    },
  }));
});
