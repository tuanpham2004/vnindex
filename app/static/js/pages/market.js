const marketCharts = []; // chart handles live outside Alpine state

document.addEventListener("alpine:init", () => {
  Alpine.data("marketPage", () => ({
    ranges: [
      { key: "3m", label: "3T", months: 3 }, { key: "6m", label: "6T", months: 6 }, { key: "1y", label: "1N", months: 12 },
      { key: "3y", label: "3N", months: 36 }, { key: "all", label: "Tất cả", months: 0 },
    ],
    range: VR.storageGet("vnrisk.market.range", "1y"),
    rows: [],
    last: null,
    change: null,
    count: 0,
    period: "",

    async init() {
      const res = await VR.api.get("/api/market?range=all");
      this.rows = res.rows;
      this.$nextTick(() => { this.draw(); this.setRange(this.range); });
    },

    setRange(key) {
      this.range = key;
      VR.storageSet("vnrisk.market.range", key);
      const months = (this.ranges.find((r) => r.key === key) || {}).months || 0;
      const rows = this.rows;
      const last = rows[rows.length - 1];
      let first = rows[0];
      if (months) {
        const d = new Date(last.Date + "T00:00:00Z");
        d.setUTCMonth(d.getUTCMonth() - months);
        const floor = d.toISOString().slice(0, 10);
        first = rows.find((r) => r.Date > floor) || rows[0];
      }
      this.last = last;
      this.change = last.VN_Index / first.VN_Index - 1;
      this.count = rows.filter((r) => r.Date >= first.Date).length;
      this.period = `${VR.fmt.date(first.Date)} – ${VR.fmt.date(last.Date)}`;
      marketCharts.forEach((c) => c.setRange(months));
    },

    draw() {
      marketCharts.splice(0).forEach((c) => c.destroy());
      const rows = this.rows;
      const group = "market";
      marketCharts.push(VRTV.create(this.$refs.price, {
        format: "index", height: 360, group, title: "Giá đóng cửa VN-Index", filename: "vnindex",
        series: [{ id: "vni", name: "VN-Index", type: "area", color: VRTV.INK, width: 1.8, data: VRTV.points(rows, "VN_Index") }],
      }));
      marketCharts.push(VRTV.create(this.$refs.volume, {
        format: "volume", height: 200, group, title: "Khối lượng giao dịch", filename: "khoi-luong",
        series: [{ id: "vol", name: "Khối lượng", type: "histogram", color: "#B9B4A9", data: VRTV.points(rows, "Volume") }],
      }));
      marketCharts.push(VRTV.create(this.$refs.ret, {
        format: "pct", digits: 2, height: 200, group, baseline: 0, title: "Lợi suất log", filename: "loi-suat",
        series: [{ id: "r", name: "Lợi suất log", type: "line", color: "#6B6862", width: 1, data: VRTV.points(rows, "r") }],
      }));
      marketCharts.push(VRTV.create(this.$refs.sigma, {
        format: "pct", digits: 2, height: 260, group, title: "Volatility proxy", filename: "sigma-target",
        series: [{ id: "s", name: "Sigma_Target", type: "line", color: VRTV.INK, width: 1.4, data: VRTV.points(rows, "sigma_target") }],
      }));
    },
  }));
});
