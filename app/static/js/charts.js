/* ECharts theme and small builders shared by all pages. Data values are decimals. */
(function () {
  "use strict";
  const { fmt } = window.VR;
  const reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const AXIS = "#CFCBC1", GRID = "#ECEAE4", TEXT2 = "#5F5C56", TEXT3 = "#9A968D";

  echarts.registerTheme("vnrisk", {
    color: ["#3D5A80", "#2A7F62", "#C0662B", "#6F88AD", "#6FA896", "#D58E5C", "#9FB0C8", "#E4B48E"],
    backgroundColor: "transparent",
    textStyle: { fontFamily: "Inter, system-ui, 'Segoe UI', sans-serif", color: TEXT2 },
    title: { textStyle: { color: "#1D1C1A", fontWeight: 600, fontSize: 14 } },
    legend: { textStyle: { color: TEXT2, fontSize: 12 }, icon: "roundRect", itemWidth: 12, itemHeight: 8 },
    categoryAxis: {
      axisLine: { lineStyle: { color: AXIS } }, axisTick: { show: false },
      axisLabel: { color: TEXT2, fontSize: 11 }, splitLine: { show: false },
    },
    valueAxis: {
      axisLine: { show: false }, axisTick: { show: false },
      axisLabel: { color: TEXT2, fontSize: 11 }, splitLine: { lineStyle: { color: GRID, type: "dashed" } },
    },
    timeAxis: {
      axisLine: { lineStyle: { color: AXIS } }, axisTick: { show: false },
      axisLabel: { color: TEXT2, fontSize: 11, hideOverlap: true }, splitLine: { show: false },
    },
    tooltip: {
      backgroundColor: "#FBFAF7", borderColor: "#E2DFD7", borderWidth: 1, padding: [8, 12],
      textStyle: { color: "#1D1C1A", fontSize: 12 },
      extraCssText: "box-shadow:0 6px 20px rgba(29,28,26,.10);border-radius:8px;",
      axisPointer: { lineStyle: { color: TEXT3, type: "dashed" }, crossStyle: { color: TEXT3 } },
    },
    dataZoom: {
      borderColor: "#E2DFD7", fillerColor: "rgba(29,28,26,.06)", handleStyle: { color: "#FBFAF7", borderColor: "#9A968D" },
      textStyle: { color: TEXT3, fontSize: 10 }, dataBackground: { lineStyle: { color: "#CFCBC1" }, areaStyle: { color: "#ECEAE4" } },
      moveHandleSize: 0, brushSelect: false,
    },
  });

  const instances = new Set();
  const observer = typeof ResizeObserver !== "undefined"
    ? new ResizeObserver((entries) => entries.forEach((e) => { const c = echarts.getInstanceByDom(e.target); if (c) c.resize(); }))
    : null;

  function init(el, group) {
    if (!el) return null;
    let chart = echarts.getInstanceByDom(el);
    if (!chart) {
      chart = echarts.init(el, "vnrisk", { renderer: "canvas" });
      if (observer) observer.observe(el);
      instances.add(chart);
    }
    if (group) chart.group = group;
    return chart;
  }

  const base = () => ({
    animationDuration: reduced ? 0 : 400,
    animationDurationUpdate: reduced ? 0 : 300,
    grid: { left: 12, right: 18, top: 36, bottom: 12, containLabel: true },
  });

  const pctAxis = (d) => (v) => fmt.pct(v, d);
  const dateAxis = (v) => {
    const d = new Date(v);
    return `${String(d.getMonth() + 1).padStart(2, "0")}/${d.getFullYear()}`;
  };

  /** Axis tooltip: date header + one row per series, values formatted by `format`. */
  function axisTooltip(format) {
    return {
      trigger: "axis",
      formatter(params) {
        if (!params.length) return "";
        const head = fmt.date(new Date(params[0].value[0]).toISOString());
        const rows = params.filter((p) => p.value[1] !== null && p.value[1] !== undefined).map((p) =>
          `<div style="display:flex;gap:16px;justify-content:space-between"><span>${p.marker}${p.seriesName}</span><b style="font-variant-numeric:tabular-nums">${format(p.value[1], p)}</b></div>`);
        return `<div style="font-weight:600;margin-bottom:4px">${head}</div>${rows.join("")}`;
      },
    };
  }

  function pairs(rows, key) { return rows.map((r) => [r.Date, r[key]]); }

  function connect(group) { echarts.connect(group); }

  window.addEventListener("vnrisk:present", () => setTimeout(() => instances.forEach((c) => c.resize()), 60));

  window.VRCharts = { init, base, pctAxis, dateAxis, axisTooltip, pairs, connect };
})();
