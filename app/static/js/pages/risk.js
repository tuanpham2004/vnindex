const riskCharts = { var: null, hy: null }; // outside Alpine state
document.addEventListener("alpine:init", () => {
  Alpine.data("riskPage", () => ({
    tab: VR.storageGet("vnrisk.risk.tab", "var"),
    model: "GRU-FIAPARCH",
    confidence: 99,
    period: "all",
    capital: 100000000,
    capitalText: VR.fmt.int(100000000),
    res: null,
    dates: [],
    sessionDate: "",
    hybrid: "GRU-FIAPARCH",
    hybridDate: "",
    hy: null,
    _timer: null,

    get violations() { return this.res ? this.res.series.filter((r) => r.Violation).length : 0; },
    get session() { return this.res ? this.res.series.find((r) => r.Date === this.sessionDate) : null; },
    get comparison() { return this.res ? VR.MODELS.map((m) => this.res.comparison.find((r) => r.Model === m)) : []; },
    get closest() {
      if (!this.res) return null;
      return this.res.comparison.reduce((a, b) => (Math.abs(b.Hit_Rate - this.res.alpha) < Math.abs(a.Hit_Rate - this.res.alpha) ? b : a)).Model;
    },
    get exportUrl() { return `/api/risk/export?model=${encodeURIComponent(this.model)}&confidence=${this.confidence}&capital=${this.capital}&period=${this.period}`; },
    get periodText() {
      if (!this.res) return "";
      return { all: "Toàn bộ giai đoạn", test: "Tập Test", live: "Sau Test" }[this.res.scope];
    },

    setPeriod(p) {
      if (p === "live" && this.res && !this.res.live_sessions) { VR.toast("Chưa có phiên nào sau tập Test.", "info"); return; }
      this.period = p;
      this.load();
    },

    exportCsv(e) {
      if (!(window.VNRISK && window.VNRISK.static) || !this.res) return; // server: normal download link
      e.preventDefault();
      const cols = ["Date", "Actual_Return", "rolling_mean", "Sigma", "VaR_Threshold", "Violation", "VaR_VND", "Actual_Loss_VND"];
      const val = (v) => (typeof v === "boolean" ? (v ? "True" : "False") : v);
      const lines = [cols.join(",")].concat(this.res.series.map((r) => cols.map((c) => val(r[c])).join(",")));
      const blob = new Blob(["\ufeff" + lines.join("\n") + "\n"], { type: "text/csv;charset=utf-8" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `var_${this.model}_${this.confidence}${this.period === "all" ? "" : "_" + this.period}.csv`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    },

    async init() {
      await this.load();
      await this.loadHybrid();
    },

    show(tab) {
      this.tab = tab;
      VR.storageSet("vnrisk.risk.tab", tab);
      this.$nextTick(() => this.drawActive());
    },

    onCapital(e) {
      this.capital = VR.parseVnd(e.target.value);
      this.capitalText = VR.fmt.int(this.capital);
      e.target.value = this.capitalText;
      clearTimeout(this._timer);
      this._timer = setTimeout(() => this.load(), 300);
    },

    async load() {
      try {
        const res = await VR.api.get(`/api/risk?model=${encodeURIComponent(this.model)}&confidence=${this.confidence}&capital=${this.capital}&period=${this.period}`);
        this.res = res;
        this.dates = res.series.map((r) => r.Date);
        if (!this.sessionDate || !this.dates.includes(this.sessionDate)) this.sessionDate = this.dates[this.dates.length - 1];
        this.$nextTick(() => this.drawActive());
      } catch (e) { /* toast shown */ }
    },

    async loadHybrid() {
      const q = new URLSearchParams({ hybrid: this.hybrid });
      if (this.hybridDate) q.set("date", this.hybridDate);
      try {
        this.hy = await VR.api.get("/api/risk/hybrid?" + q.toString());
        if (!this.hybridDate) this.hybridDate = this.hy.date;
        this.$nextTick(() => this.drawActive());
      } catch (e) { /* toast shown */ }
    },

    drawActive() {
      if (this.tab === "var" && this.res) this.drawVar();
      if (this.tab === "tests" && this.res) this.drawHits();
      if (this.tab === "hybrid" && this.hy) this.drawHybrid();
    },

    drawVar() {
      const rows = this.res.series;
      if (riskCharts.var) riskCharts.var.destroy();
      const markers = rows.filter((r) => r.Violation).map((r) => ({ time: r.Date, position: "inBar", color: "#B23A2E", shape: "circle", size: 0.9 }));
      const live = this.res.live_start;
      if (this.res.scope === "all" && live && rows.some((r) => r.Date === live)) {
        markers.push({ time: live, position: "aboveBar", color: "#1D1C1A", shape: "arrowDown", text: "Sau Test" });
        markers.sort((a, b) => (a.time < b.time ? -1 : a.time > b.time ? 1 : 0));
      }
      riskCharts.var = VRTV.create(this.$refs.varChart, {
        format: "pct", digits: 2, height: 400, ranges: true, initialMonths: 6, baseline: 0, title: "Lợi suất thực tế và ngưỡng VaR", filename: `var-${this.model}-${this.confidence}`,
        onClick: (t) => { if (this.dates.includes(t)) this.sessionDate = t; },
        series: [
          { id: "ret", name: "Lợi suất log", type: "line", color: "#8A867E", width: 1.2, data: VRTV.points(rows, "Actual_Return"), markers },
          { id: "var", name: `Ngưỡng VaR ${this.res.confidence}%`, type: "line", color: "#1D1C1A", width: 1.6, style: 2, data: VRTV.points(rows, "VaR_Threshold") },
        ],
      });
    },

    drawHits() {
      const rows = this.comparison;
      const chart = VRCharts.init(this.$refs.hitChart);
      chart.setOption(Object.assign(VRCharts.base(), {
        tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, formatter: (p) => `<b>${p[0].name}</b><br>Tỷ lệ vi phạm: ${VR.fmt.pct(p[0].value, 2)}` },
        xAxis: { type: "category", data: rows.map((r) => r.Model), axisLabel: { interval: 0, color: "#1D1C1A" } },
        yAxis: { type: "value", axisLabel: { formatter: VRCharts.pctAxis(1) } },
        series: [{
          type: "bar", barWidth: "52%",
          data: rows.map((r) => ({ value: r.Hit_Rate, itemStyle: { color: VR.MODEL_COLORS[r.Model], borderRadius: [4, 4, 0, 0] } })),
          label: { show: true, position: "top", formatter: (p) => VR.fmt.pct(p.value, 2), color: "#1D1C1A", fontSize: 11 },
          markLine: { symbol: "none", data: [{ yAxis: this.res.alpha }], lineStyle: { color: "#B23A2E", type: "dashed", width: 1.4 },
            label: { formatter: "Danh nghĩa " + VR.fmt.pct(this.res.alpha, 0), position: "insideEndTop", color: "#B23A2E" } },
        }],
      }), true);
    },

    drawHybrid() {
      const h = this.hy;
      const low = Math.min(h.baseline, h.value);
      const wf = VRCharts.init(this.$refs.waterfall);
      wf.setOption(Object.assign(VRCharts.base(), {
        tooltip: { show: false },
        xAxis: { type: "category", data: ["Baseline", "Hiệu chỉnh", "Hybrid"], axisLabel: { color: "#1D1C1A" } },
        yAxis: { type: "value", axisLabel: { formatter: VRCharts.pctAxis(2) } },
        series: [
          { type: "bar", stack: "w", silent: true, itemStyle: { color: "transparent" }, data: [0, low, 0] },
          {
            type: "bar", stack: "w", barWidth: "46%",
            data: [
              { value: h.baseline, itemStyle: { color: VR.MODEL_COLORS[h.baseline_model] } },
              { value: Math.abs(h.correction), itemStyle: { color: h.correction < 0 ? "#3F7D58" : "#9A6A1E" } },
              { value: h.value, itemStyle: { color: VR.MODEL_COLORS[h.hybrid] } },
            ],
            label: { show: true, position: "top", color: "#1D1C1A", fontWeight: 600,
              formatter: (p) => (p.dataIndex === 1 ? VR.fmt.pp(h.correction, 4) : VR.fmt.pct(p.value, 4)) },
          },
        ],
      }), true);
      const rows = h.series;
      if (riskCharts.hy) riskCharts.hy.destroy();
      riskCharts.hy = VRTV.create(this.$refs.hybridSeries, {
        format: "pct", digits: 2, height: 300, ranges: true, initialMonths: 6, title: "Sigma_Target, baseline và hybrid", filename: `hybrid-${h.hybrid}`,
        onClick: (t) => { if (h.dates.includes(t)) { this.hybridDate = t; this.loadHybrid(); } },
        series: [
          VRTV.modelSeries(rows, "Sigma_Target", { width: 2.2, color: "rgba(29,28,26,.7)" }),
          VRTV.modelSeries(rows, h.baseline_model, { style: 0, width: 1.5 }),
          VRTV.modelSeries(rows, h.hybrid, { style: 0, width: 1.5, markers: [{ time: h.date, position: "aboveBar", color: "#1D1C1A", shape: "arrowDown", text: VR.fmt.date(h.date) }] }),
        ],
      });
    },
  }));
});
