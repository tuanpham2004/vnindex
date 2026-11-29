/* Fetch helpers, toasts and vi-VN formatters shared by every page. */
(function () {
  "use strict";

  // Family = hue; model within a family = shade (bars, tags) or line style (lines).
  const FAMILY_COLOR = { econometric: "#3D5A80", deep: "#2A7F62", hybrid: "#C0662B" };
  const MODEL_COLORS = {
    "GARCH": "#3D5A80", "APARCH": "#6F88AD", "FIAPARCH": "#9FB0C8",
    "LSTM": "#6FA896", "GRU": "#2A7F62",
    "GRU-GARCH": "#C0662B", "GRU-APARCH": "#D58E5C", "GRU-FIAPARCH": "#E4B48E",
    "Sigma_Target": "#1D1C1A",
  };
  // lineStyle: 0 solid, 1 dotted, 2 dashed (Lightweight Charts LineStyle)
  const MODEL_LINE = {
    "GARCH": { color: "#3D5A80", style: 0 }, "APARCH": { color: "#3D5A80", style: 2 }, "FIAPARCH": { color: "#3D5A80", style: 1 },
    "LSTM": { color: "#2A7F62", style: 2 }, "GRU": { color: "#2A7F62", style: 0 },
    "GRU-GARCH": { color: "#C0662B", style: 0 }, "GRU-APARCH": { color: "#C0662B", style: 2 }, "GRU-FIAPARCH": { color: "#C0662B", style: 1 },
    "Sigma_Target": { color: "#1D1C1A", style: 0, width: 2.5 },
  };
  const FAMILY = {
    "GARCH": "econometric", "APARCH": "econometric", "FIAPARCH": "econometric",
    "LSTM": "deep", "GRU": "deep",
    "GRU-GARCH": "hybrid", "GRU-APARCH": "hybrid", "GRU-FIAPARCH": "hybrid",
  };
  const FAMILY_LABEL = { econometric: "Kinh tế lượng", deep: "Học sâu", hybrid: "Hybrid" };
  // Display order: grouped by family.
  const MODELS = ["GARCH", "APARCH", "FIAPARCH", "LSTM", "GRU", "GRU-GARCH", "GRU-APARCH", "GRU-FIAPARCH"];

  function toast(message, kind) {
    const host = document.getElementById("toasts");
    if (!host) return;
    const el = document.createElement("div");
    el.className = "toast " + (kind || "error");
    el.textContent = message;
    host.appendChild(el);
    setTimeout(() => { el.style.opacity = "0"; el.style.transition = "opacity .2s"; }, 5200);
    setTimeout(() => el.remove(), 5500);
  }

  async function request(url, options) {
    if (window.VNRISK && window.VNRISK.static && window.VRStatic) {
      try {
        return await window.VRStatic.handle(url, options);
      } catch (e) {
        const err = e instanceof Error ? e : new Error(String(e));
        if (!(options && options.silent)) toast(err.message);
        throw err;
      }
    }
    let res;
    try {
      res = await fetch(url, options);
    } catch (e) {
      const msg = "Không kết nối được máy chủ. Kiểm tra ứng dụng còn đang chạy.";
      toast(msg);
      throw new Error(msg);
    }
    let body = null;
    const type = res.headers.get("content-type") || "";
    if (type.includes("application/json")) body = await res.json();
    if (!res.ok) {
      const msg = (body && body.error) || `Lỗi máy chủ (${res.status}).`;
      const err = new Error(msg);
      err.status = res.status;
      err.silent = options && options.silent;
      if (!err.silent) toast(msg);
      throw err;
    }
    return body;
  }

  const api = {
    get: (url, opts) => request(url, Object.assign({ headers: { Accept: "application/json" } }, opts)),
    post: (url, payload, opts) => request(url, Object.assign({
      method: "POST", headers: { "Content-Type": "application/json", Accept: "application/json" }, body: JSON.stringify(payload),
    }, opts)),
    postForm: (url, form, opts) => request(url, Object.assign({ method: "POST", body: form }, opts)),
  };

  const nf = {};
  function numberFormat(min, max) {
    const key = min + ":" + max;
    if (!nf[key]) nf[key] = new Intl.NumberFormat("vi-VN", { minimumFractionDigits: min, maximumFractionDigits: max });
    return nf[key];
  }
  const isNum = (v) => typeof v === "number" && isFinite(v);

  const fmt = {
    /** decimal -> percent string, e.g. 0.01234 -> "1,23%" */
    pct(v, d = 2) { return isNum(v) ? numberFormat(d, d).format(v * 100) + "%" : "—"; },
    /** decimal -> signed percentage points */
    pp(v, d = 4) { return isNum(v) ? (v > 0 ? "+" : "") + numberFormat(d, d).format(v * 100) + " điểm %" : "—"; },
    num(v, d = 2) { return isNum(v) ? numberFormat(d, d).format(v) : "—"; },
    int(v) { return isNum(v) ? numberFormat(0, 0).format(v) : "—"; },
    vnd(v) { return isNum(v) ? numberFormat(0, 0).format(Math.round(v)) + " ₫" : "—"; },
    p(v) { return isNum(v) ? (v < 1e-4 ? v.toExponential(2).replace(".", ",") : numberFormat(4, 4).format(v)) : "—"; },
    sci(v, d = 3) {
      if (!isNum(v)) return "—";
      const [m, e] = v.toExponential(d).split("e");
      return m.replace(".", ",") + " × 10" + String(parseInt(e, 10)).replace(/-/g, "⁻").replace(/\d/g, (c) => "⁰¹²³⁴⁵⁶⁷⁸⁹"[c]);
    },
    /** "YYYY-MM-DD" -> "dd/mm/yyyy" */
    date(s) { if (!s) return "—"; const [y, m, d] = String(s).slice(0, 10).split("-"); return `${d}/${m}/${y}`; },
    /** next weekday after ISO date (holidays are not modelled) */
    nextWeekday(s) {
      const d = new Date(s + "T00:00:00");
      do { d.setDate(d.getDate() + 1); } while (d.getDay() === 0 || d.getDay() === 6);
      return d.toISOString().slice(0, 10);
    },
  };

  function parseVnd(text) {
    const digits = String(text || "").replace(/[^\d]/g, "");
    return digits ? Math.min(Number(digits), 1e15) : 0;
  }

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  /** Minimal, safe markdown: paragraphs, "- " lists, **bold**, headings as bold. */
  function markdown(text) {
    const blocks = String(text || "").trim().split(/\n{2,}/);
    return blocks.map((block) => {
      const lines = block.split("\n");
      const inline = (s) => escapeHtml(s).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
      if (lines.every((l) => /^\s*[-*]\s+/.test(l))) {
        return "<ul>" + lines.map((l) => "<li>" + inline(l.replace(/^\s*[-*]\s+/, "")) + "</li>").join("") + "</ul>";
      }
      return lines.map((l) => {
        if (/^#{1,6}\s/.test(l)) return "<p><strong>" + inline(l.replace(/^#{1,6}\s/, "")) + "</strong></p>";
        if (/^\s*[-*]\s+/.test(l)) return "<ul><li>" + inline(l.replace(/^\s*[-*]\s+/, "")) + "</li></ul>";
        return "<p>" + inline(l) + "</p>";
      }).join("");
    }).join("");
  }

  function storageGet(key, fallback) {
    try { const v = localStorage.getItem(key); return v === null ? fallback : v; } catch (e) { return fallback; }
  }
  function storageSet(key, value) {
    try { localStorage.setItem(key, value); } catch (e) { /* storage unavailable */ }
  }

  window.VR = { api, toast, fmt, parseVnd, escapeHtml, markdown, storageGet, storageSet, MODEL_COLORS, MODEL_LINE, FAMILY_COLOR, FAMILY, FAMILY_LABEL, MODELS };
})();
