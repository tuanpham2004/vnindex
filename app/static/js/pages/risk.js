document.addEventListener("alpine:init", () => {
  Alpine.data("riskPage", () => ({
    tab: VR.storageGet("vnrisk.risk.tab", "var"),
    model: "GRU-FIAPARCH",
    confidence: 99,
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
    get exportUrl() { return `/api/risk/export?model=${encodeURIComponent(this.model)}&confidence=${this.confidence}&capital=${this.capital}`; },

    exportCsv(e) {
      if (!(window.VNRISK && window.VNRISK.static) || !this.res) return; // server: normal download link
      e.preventDefault();
      const cols = ["Date", "Actual_Return", "rolling_mean", "Sigma", "VaR_Threshold", "Violation", "VaR_VND", "Actual_Loss_VND"];
      const val = (v) => (typeof v === "boolean" ? (v ? "True" : "False") : v);
      const lines = [cols.join(",")].concat(this.res.series.map((r) => cols.map((c) => val(r[c])).join(",")));
      const blob = new Blob(["\ufeff" + lines.join("\n") + "\n"], { type: "text/csv;charset=utf-8" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `var_${this.model}_${this.confidence}.csv`;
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
        const res = await VR.api.get(`/api/risk?model=${encodeURIComponent(this.model)}&confidence=${this.confidence}&capital=${this.capital}`);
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
      const chart = VRCharts.init(this.$refs.varChart);
      chart.setOption(Object.assign(VRCharts.base(), {
        grid: { left: 12, right: 18, top: 16, bottom: 56, containLabel: true },
        tooltip: VRCharts.axisTooltip((v) => VR.fmt.pct(v, 3)),
        xAxis: { type: "time", axisLabel: { formatter: VRCharts.dateAxis } },
        yAxis: { type: "value", axisLabel: { formatter: VRCharts.pctAxis(0) } },
        dataZoom: [{ type: "inside" }, { type: "slider", height: 22, bottom: 8 }],
        series: [
          { name: "Lợi suất log", type: "line", showSymbol: false, data: VRCharts.pairs(rows, "Actual_Return"), lineStyle: { width: 1, color: "#94A3B8" }, itemStyle: { color: "#94A3B8" } },
          { name: `Ngưỡng VaR ${this.res.confidence}%`, type: "line", showSymbol: false, data: VRCharts.pairs(rows, "VaR_Threshold"), lineStyle: { width: 1.6, color: "#1E4E8C", type: "dashed" }, itemStyle: { color: "#1E4E8C" } },
          { name: "Vi phạm", type: "scatter", symbolSize: 8, data: rows.filter((r) => r.Violation).map((r) => [r.Date, r.Actual_Return]), itemStyle: { color: "#B91C1C" }, z: 5 },
        ],
      }), true);
    },

    drawHits() {
      const rows = this.comparison;
      const chart = VRCharts.init(this.$refs.hitChart);
      chart.setOption(Object.assign(VRCharts.base(), {
        tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, formatter: (p) => `<b>${p[0].name}</b><br>Tỷ lệ vi phạm: ${VR.fmt.pct(p[0].value, 2)}` },
        xAxis: { type: "category", data: rows.map((r) => r.Model), axisLabel: { interval: 0, color: "#0F172A" } },
        yAxis: { type: "value", axisLabel: { formatter: VRCharts.pctAxis(1) } },
        series: [{
          type: "bar", barWidth: "52%",
          data: rows.map((r) => ({ value: r.Hit_Rate, itemStyle: { color: VR.MODEL_COLORS[r.Model], borderRadius: [4, 4, 0, 0] } })),
          label: { show: true, position: "top", formatter: (p) => VR.fmt.pct(p.value, 2), color: "#0F172A", fontSize: 11 },
          markLine: { symbol: "none", data: [{ yAxis: this.res.alpha }], lineStyle: { color: "#B91C1C", type: "dashed", width: 1.4 },
            label: { formatter: "Danh nghĩa " + VR.fmt.pct(this.res.alpha, 0), position: "insideEndTop", color: "#B91C1C" } },
        }],
      }), true);
    },

    drawHybrid() {
      const h = this.hy;
      const low = Math.min(h.baseline, h.value);
      const wf = VRCharts.init(this.$refs.waterfall);
      wf.setOption(Object.assign(VRCharts.base(), {
        tooltip: { show: false },
        xAxis: { type: "category", data: ["Baseline", "Hiệu chỉnh", "Hybrid"], axisLabel: { color: "#0F172A" } },
        yAxis: { type: "value", axisLabel: { formatter: VRCharts.pctAxis(2) } },
        series: [
          { type: "bar", stack: "w", silent: true, itemStyle: { color: "transparent" }, data: [0, low, 0] },
          {
            type: "bar", stack: "w", barWidth: "46%",
            data: [
              { value: h.baseline, itemStyle: { color: VR.MODEL_COLORS[h.baseline_model] } },
              { value: Math.abs(h.correction), itemStyle: { color: h.correction < 0 ? "#0F766E" : "#B45309" } },
              { value: h.value, itemStyle: { color: VR.MODEL_COLORS[h.hybrid] } },
            ],
            label: { show: true, position: "top", color: "#0F172A", fontWeight: 600,
              formatter: (p) => (p.dataIndex === 1 ? VR.fmt.pp(h.correction, 4) : VR.fmt.pct(p.value, 4)) },
          },
        ],
      }), true);
      const rows = h.series;
      const s = VRCharts.init(this.$refs.hybridSeries);
      s.setOption(Object.assign(VRCharts.base(), {
        grid: { left: 12, right: 18, top: 36, bottom: 12, containLabel: true },
        legend: { top: 0, left: 0 },
        tooltip: VRCharts.axisTooltip((v) => VR.fmt.pct(v, 3)),
        xAxis: { type: "time", axisLabel: { formatter: VRCharts.dateAxis } },
        yAxis: { type: "value", axisLabel: { formatter: VRCharts.pctAxis(1) } },
        dataZoom: [{ type: "inside" }],
        series: [
          { name: "Sigma_Target", type: "line", showSymbol: false, data: VRCharts.pairs(rows, "Sigma_Target"), lineStyle: { width: 2.2, color: "#334155", opacity: .5 }, itemStyle: { color: "#334155" } },
          { name: h.baseline_model, type: "line", showSymbol: false, data: VRCharts.pairs(rows, h.baseline_model), lineStyle: { width: 1.4, color: VR.MODEL_COLORS[h.baseline_model] }, itemStyle: { color: VR.MODEL_COLORS[h.baseline_model] } },
          { name: h.hybrid, type: "line", showSymbol: false, data: VRCharts.pairs(rows, h.hybrid), lineStyle: { width: 1.4, color: VR.MODEL_COLORS[h.hybrid] }, itemStyle: { color: VR.MODEL_COLORS[h.hybrid] },
            markLine: { symbol: "none", silent: true, data: [{ xAxis: h.date }], lineStyle: { color: "#94A3B8", type: "dashed" }, label: { show: false } } },
        ],
      }), true);
    },
  }));
});
