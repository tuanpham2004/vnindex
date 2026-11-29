/* TradingView-style time-series charts (Lightweight Charts) with a shared look:
   crosshair with axis labels, floating legend that follows the cursor, wheel zoom, drag pan,
   drag the price axis to stretch, double-click to reset, range buttons, synced crosshair
   across a group, legend hover = focus one series, legend click = hide/show, PNG export. */
(function () {
  "use strict";
  const LW = window.LightweightCharts;
  const { fmt } = window.VR;
  const INK = "#1D1C1A", MUTED = "#9A968D", GRID = "#ECEAE4", DIM = "#D9D6CE";
  const groups = {};

  const formatters = {
    pct: (d) => (v) => fmt.pct(v, d === undefined ? 2 : d),
    index: () => (v) => fmt.num(v, 2),
    volume: () => (v) => fmt.num(v / 1e6, 1) + "M",
  };

  function el(tag, cls, html) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (html !== undefined) e.innerHTML = html;
    return e;
  }

  function swatch(spec) {
    const dash = spec.style === 2 ? "5 3" : spec.style === 1 ? "1.5 2.5" : "";
    const w = spec.width || 2;
    if (spec.type === "histogram") return `<i class="tv-sw" style="background:${spec.color}"></i>`;
    return `<svg class="tv-line" width="18" height="8" aria-hidden="true"><line x1="1" y1="4" x2="17" y2="4" stroke="${spec.color}" stroke-width="${w}" stroke-dasharray="${dash}" stroke-linecap="round"/></svg>`;
  }

  function monthsBack(iso, months) {
    const d = new Date(iso + "T00:00:00Z");
    d.setUTCMonth(d.getUTCMonth() - months);
    return d.toISOString().slice(0, 10);
  }

  /**
   * create(container, options)
   *  options.series: [{ id, name, type: "line"|"area"|"histogram", data: [{time, value}], color, style, width, visible }]
   *  options.format: "pct" | "index" | "volume", options.digits
   *  options.ranges: true for 1T/3T/6T/1N/Tất cả buttons; options.group: sync key
   *  options.height (px), options.title (aria label), options.onCrosshair(time|null), options.onClick(time)
   */
  function create(container, options) {
    const o = Object.assign({ format: "pct", digits: 2, ranges: false, height: 320, legend: true }, options);
    const priceFmt = formatters[o.format](o.digits);
    container.classList.add("tv");
    container.innerHTML = "";
    container.setAttribute("role", "img");
    if (o.title) container.setAttribute("aria-label", o.title);

    const toolbar = el("div", "tv-toolbar");
    const left = el("div", "tv-ranges");
    const right = el("div", "tv-actions");
    toolbar.append(left, right);
    const holder = el("div", "tv-holder");
    holder.style.height = o.height + "px";
    const legend = el("div", "tv-legend");
    // Many series: legend sits above the plot instead of covering it.
    const outside = (o.series || []).filter((x) => x.legend !== false).length > 3;
    if (outside) { legend.classList.add("outside"); container.append(toolbar, legend, holder); }
    else { holder.appendChild(legend); container.append(toolbar, holder); }

    const chart = LW.createChart(holder, {
      autoSize: true,
      layout: { background: { type: "solid", color: "transparent" }, textColor: "#5F5C56", fontSize: 11,
                fontFamily: "Inter, system-ui, 'Segoe UI', sans-serif", attributionLogo: true },
      grid: { vertLines: { visible: false }, horzLines: { color: GRID } },
      rightPriceScale: { borderVisible: false, scaleMargins: { top: 0.14, bottom: 0.08 } },
      timeScale: { borderVisible: false, rightOffset: 3, lockVisibleTimeRangeOnResize: true },
      crosshair: {
        mode: LW.CrosshairMode.Normal,
        vertLine: { color: MUTED, style: LW.LineStyle.Dashed, width: 1, labelBackgroundColor: INK },
        horzLine: { color: MUTED, style: LW.LineStyle.Dashed, width: 1, labelBackgroundColor: INK },
      },
      localization: { locale: "vi-VN", dateFormat: "dd/MM/yyyy", priceFormatter: priceFmt },
      handleScale: { axisPressedMouseMove: { time: true, price: true }, mouseWheel: true, pinch: true, axisDoubleClickReset: true },
      handleScroll: { mouseWheel: false, pressedMouseMove: true, horzTouchDrag: true, vertTouchDrag: false },
      kineticScroll: { mouse: false, touch: true },
    });

    const handle = { chart, container, series: {}, specs: {}, lookup: {}, focused: null, rest: null, group: o.group, last: null };

    function addSeries(spec) {
      const s = Object.assign({ type: "line", width: 2, style: 0, visible: true }, spec);
      let api;
      const common = { priceFormat: { type: "custom", formatter: priceFmt, minMove: 1e-6 }, lastValueVisible: s.lastValue !== false,
                       priceLineVisible: false, visible: s.visible, title: "" };
      if (s.type === "area") {
        api = chart.addAreaSeries(Object.assign({ lineColor: s.color, lineWidth: s.width, topColor: s.fill || "rgba(29,28,26,0.10)",
          bottomColor: "rgba(29,28,26,0.0)", crosshairMarkerRadius: 4 }, common));
      } else if (s.type === "histogram") {
        api = chart.addHistogramSeries(Object.assign({ color: s.color, base: 0 }, common, { lastValueVisible: false }));
      } else {
        api = chart.addLineSeries(Object.assign({ color: s.color, lineWidth: s.width, lineStyle: s.style, crosshairMarkerRadius: 3.5,
          lineType: LW.LineType.Simple }, common));
      }
      api.setData(s.data);
      handle.series[s.id] = api;
      handle.specs[s.id] = s;
      handle.lookup[s.id] = new Map(s.data.map((p) => [p.time, p.value]));
      if (s.markers) api.setMarkers(s.markers);
      return api;
    }
    (o.series || []).forEach(addSeries);
    if (o.baseline !== undefined) {
      const first = Object.values(handle.series)[0];
      if (first) first.createPriceLine({ price: o.baseline, color: MUTED, lineWidth: 1, lineStyle: LW.LineStyle.Solid, axisLabelVisible: false });
    }

    // ---------- legend ----------
    const legendHead = el("div", "tv-date");
    const legendItems = el("div", "tv-items");
    legend.append(legendHead, legendItems);
    const itemEls = {};
    Object.values(handle.specs).forEach((s) => {
      if (s.legend === false) return;
      const it = el("button", "tv-item", `${swatch(s)}<span class="n">${s.name}</span><span class="v"></span>`);
      it.type = "button";
      it.title = "Rê chuột: làm nổi bật · Bấm: ẩn/hiện";
      it.addEventListener("mouseenter", () => focus(s.id));
      it.addEventListener("mouseleave", () => focus(handle.rest || null));
      it.addEventListener("click", () => toggle(s.id));
      legendItems.appendChild(it);
      itemEls[s.id] = it;
    });
    if (!o.legend) legend.style.display = "none";

    function lastTime() {
      let t = null;
      Object.values(handle.specs).forEach((s) => { const d = s.data[s.data.length - 1]; if (d && (!t || d.time > t)) t = d.time; });
      return t;
    }
    function renderLegend(time) {
      const t = time || lastTime();
      legendHead.textContent = t ? fmt.date(t) : "";
      Object.entries(itemEls).forEach(([id, it]) => {
        const v = handle.lookup[id].get(t);
        it.querySelector(".v").textContent = v === undefined || v === null ? "—" : priceFmt(v);
      });
    }
    renderLegend(null);

    function focus(id) {
      handle.focused = id;
      Object.entries(handle.series).forEach(([sid, api]) => {
        const s = handle.specs[sid];
        const on = id === null || sid === id || s.keep;
        const color = on ? s.color : DIM;
        if (s.type === "area") api.applyOptions({ lineColor: color });
        else api.applyOptions({ color, lineWidth: sid === id ? Math.max(3, s.width + 1) : s.width });
        if (itemEls[sid]) itemEls[sid].classList.toggle("dim", !on);
      });
    }
    function toggle(id) {
      const s = handle.specs[id];
      s.visible = !s.visible;
      handle.series[id].applyOptions({ visible: s.visible });
      itemEls[id].classList.toggle("off", !s.visible);
    }
    handle.focus = focus;
    handle.toggle = toggle;

    // ---------- crosshair, sync, clicks ----------
    let syncing = false;
    chart.subscribeCrosshairMove((param) => {
      const t = param && param.time ? (typeof param.time === "string" ? param.time : toIso(param.time)) : null;
      renderLegend(t);
      if (o.onCrosshair) o.onCrosshair(t);
      if (!o.group || syncing) return;
      (groups[o.group] || []).forEach((h) => {
        if (h === handle) return;
        h._syncCrosshair(t);
      });
    });
    handle._syncCrosshair = (t) => {
      const id = Object.keys(handle.series)[0];
      const v = t ? handle.lookup[id].get(t) : undefined;
      syncing = true;
      if (t && v !== undefined) chart.setCrosshairPosition(v, t, handle.series[id]);
      else chart.clearCrosshairPosition();
      renderLegend(t);
      syncing = false;
    };
    if (o.onClick) chart.subscribeClick((p) => { if (p && p.time) o.onClick(typeof p.time === "string" ? p.time : toIso(p.time)); });

    if (o.group) {
      groups[o.group] = (groups[o.group] || []).filter((h) => h.container.isConnected && h.container !== container);
      groups[o.group].push(handle);
      chart.timeScale().subscribeVisibleLogicalRangeChange((range) => {
        if (syncing || !range) return;
        (groups[o.group] || []).forEach((h) => {
          if (h === handle) return;
          h._syncing(true);
          h.chart.timeScale().setVisibleLogicalRange(range);
          h._syncing(false);
        });
      });
    }
    handle._syncing = (v) => { syncing = v; };

    // ---------- toolbar ----------
    function setRange(months, btn) {
      const end = lastTime();
      if (!end) return;
      if (!months) chart.timeScale().fitContent();
      else chart.timeScale().setVisibleRange({ from: monthsBack(end, months), to: end });
      left.querySelectorAll("button").forEach((b) => b.classList.toggle("on", b === btn));
    }
    handle.setRange = (months) => setRange(months, null);
    if (o.ranges) {
      [["1T", 1], ["3T", 3], ["6T", 6], ["1N", 12], ["Tất cả", 0]].forEach(([label, m]) => {
        const b = el("button", "tv-btn", label);
        b.type = "button";
        b.addEventListener("click", () => setRange(m, b));
        left.appendChild(b);
      });
    }
    const hint = el("span", "tv-hint", "Cuộn: zoom · Kéo: di chuyển · Kéo trục giá: giãn · Nhấp đúp: đặt lại");
    const reset = el("button", "tv-btn icon-only", '<svg class="icon"><use href="' + (window.VNRISK ? window.VNRISK.base : "") + '/static/vendor/lucide-sprite.svg#i-rotate-ccw"></use></svg>');
    reset.type = "button"; reset.title = "Đặt lại khung nhìn"; reset.setAttribute("aria-label", "Đặt lại khung nhìn");
    reset.addEventListener("click", () => resetView());
    const shot = el("button", "tv-btn icon-only", '<svg class="icon"><use href="' + (window.VNRISK ? window.VNRISK.base : "") + '/static/vendor/lucide-sprite.svg#i-camera"></use></svg>');
    shot.type = "button"; shot.title = "Tải ảnh PNG"; shot.setAttribute("aria-label", "Tải ảnh PNG");
    shot.addEventListener("click", () => {
      const canvas = chart.takeScreenshot();
      const a = document.createElement("a");
      a.href = canvas.toDataURL("image/png");
      a.download = (o.filename || "vnrisk-chart") + ".png";
      a.click();
    });
    right.append(hint, reset, shot);

    function resetView() {
      chart.priceScale("right").applyOptions({ autoScale: true });
      if (o.initialMonths) setRange(o.initialMonths, left.querySelectorAll("button")[[1, 3, 6, 12].indexOf(o.initialMonths)] || null);
      else chart.timeScale().fitContent();
      focus(handle.rest || null);
    }
    holder.addEventListener("dblclick", resetView);
    handle.reset = resetView;

    handle.setData = (id, data) => {
      handle.series[id].setData(data);
      handle.specs[id].data = data;
      handle.lookup[id] = new Map(data.map((p) => [p.time, p.value]));
      renderLegend(null);
    };
    handle.setMarkers = (id, markers) => handle.series[id].setMarkers(markers);
    handle.destroy = () => { chart.remove(); container.innerHTML = ""; };

    // Apply the initial window only once the chart has a real width: a chart created inside a
    // hidden tab has width 0 and would otherwise keep a broken bar spacing after it is shown.
    const applyInitial = () => {
      if (o.initialMonths) setRange(o.initialMonths, left.querySelectorAll("button")[[1, 3, 6, 12].indexOf(o.initialMonths)] || null);
      else chart.timeScale().fitContent();
    };
    if (holder.clientWidth > 0) applyInitial();
    else if (typeof ResizeObserver !== "undefined") {
      const ro = new ResizeObserver(() => {
        if (holder.clientWidth > 0) { ro.disconnect(); requestAnimationFrame(applyInitial); }
      });
      ro.observe(holder);
    }
    return handle;
  }

  function toIso(t) {
    if (typeof t === "object" && t.year) return `${t.year}-${String(t.month).padStart(2, "0")}-${String(t.day).padStart(2, "0")}`;
    return new Date(t * 1000).toISOString().slice(0, 10);
  }

  /** rows [{Date, key}] -> [{time, value}] skipping null */
  function points(rows, key) {
    const out = [];
    for (const r of rows) if (r[key] !== null && r[key] !== undefined) out.push({ time: r.Date, value: r[key] });
    return out;
  }

  /** Build a line-series spec for a model using the family colour + dash convention. */
  function modelSeries(rows, model, extra) {
    const spec = VR.MODEL_LINE[model] || { color: INK, style: 0 };
    return Object.assign({ id: model, name: model, type: "line", data: points(rows, model), color: spec.color, style: spec.style,
                           width: spec.width || 1.8, keep: model === "Sigma_Target" }, extra);
  }

  window.VRTV = { create, points, modelSeries, INK, MUTED, DIM };
})();
