/* Static-site data layer: answers the same /api/... calls from precomputed JSON (data/*.json).
   Every number comes from the Python build (scripts/build_static.py); the browser only filters,
   scales by capital and applies the VaR formula, mirroring the server code line by line. */
(function () {
  "use strict";
  const CFG = window.VNRISK || {};
  const BASE = CFG.base || "";
  const MODELS = ["GARCH", "APARCH", "FIAPARCH", "LSTM", "GRU", "GRU-APARCH", "GRU-GARCH", "GRU-FIAPARCH"];
  const FAMILIES = {
    GARCH: "econometric", APARCH: "econometric", FIAPARCH: "econometric", LSTM: "deep", GRU: "deep",
    "GRU-GARCH": "hybrid", "GRU-APARCH": "hybrid", "GRU-FIAPARCH": "hybrid",
  };

  class ApiError extends Error {
    constructor(message, status) { super(message); this.status = status || 422; }
  }

  // ---------- loading (versioned by build time so a new deploy is never served from cache) ----------
  let metaPromise = null;
  const cache = {};
  function loadMeta(fresh) {
    if (fresh || !metaPromise) {
      metaPromise = fetch(`${BASE}/data/meta.json?t=${Date.now()}`, { cache: "no-store" }).then((r) => {
        if (!r.ok) throw new ApiError("Không tải được dữ liệu của trang.", r.status);
        return r.json();
      });
    }
    return metaPromise;
  }
  async function load(name) {
    const meta = await loadMeta();
    const key = name + "|" + meta.built_at;
    if (!cache[key]) {
      cache[key] = fetch(`${BASE}/data/${name}?v=${encodeURIComponent(meta.built_at)}`).then((r) => {
        if (!r.ok) throw new ApiError("Không tải được dữ liệu của trang.", r.status);
        return r.json();
      });
    }
    return cache[key];
  }
  const clone = (o) => JSON.parse(JSON.stringify(o));
  const dmy = (iso) => { const [y, m, d] = iso.slice(0, 10).split("-"); return `${d}/${m}/${y}`; };
  const isoOk = (s) => /^\d{4}-\d{2}-\d{2}$/.test(s) && !isNaN(new Date(s + "T00:00:00Z"));

  function minusYears(iso, years) {
    const d = new Date(iso + "T00:00:00Z");
    d.setUTCFullYear(d.getUTCFullYear() - years);
    return d.toISOString().slice(0, 10);
  }

  // ---------- handlers mirroring app/api/routes.py ----------
  async function market(q) {
    const range = q.get("range") || "1y";
    if (!["1y", "3y", "all"].includes(range)) throw new ApiError("Tham số không hợp lệ: range.");
    const all = (await load("market.json")).rows;
    let rows = all;
    if (range !== "all") {
      const floor = minusYears(all[all.length - 1].Date, range === "1y" ? 1 : 3);
      rows = all.filter((r) => r.Date > floor);
    }
    return { range, period: `${dmy(rows[0].Date)} – ${dmy(rows[rows.length - 1].Date)}`, rows };
  }

  const BOUND_KEYS = ["test_start", "test_end", "data_start", "data_end", "live_start", "test_sessions", "live_sessions"];
  const NO_LIVE = "Chưa có phiên nào sau tập Test. Bấm “Cập nhật giá mới nhất” để tải dữ liệu mới.";

  async function historical(q) {
    const src = await load("historical.json");
    const chosen = q.get("models") ? q.get("models").split(",").filter(Boolean) : MODELS.slice();
    const unknown = chosen.filter((m) => !MODELS.includes(m));
    if (unknown.length) throw new ApiError(`Mô hình không hợp lệ: ${unknown.join(", ")}`);
    const start = q.get("start"), end = q.get("end");
    if (start && !isoOk(start)) throw new ApiError(`Ngày bắt đầu không hợp lệ: ${start}`);
    if (end && !isoOk(end)) throw new ApiError(`Ngày kết thúc không hợp lệ: ${end}`);
    if (start && end && start > end) throw new ApiError("Ngày bắt đầu phải trước ngày kết thúc.");
    const lo = start || src.data_start, hi = end || src.data_end;
    const view = src.rows.filter((r) => r.Date >= lo && r.Date <= hi);
    if (!view.length) throw new ApiError("Không có phiên dự báo trong khoảng ngày đã chọn.");
    const errors = chosen.map((m) => {
      let se = 0, ae = 0;
      for (const r of view) { const e = r[m] - r.Sigma_Target; se += e * e; ae += Math.abs(e); }
      return { Model: m, MSE: se / view.length, MAE: ae / view.length, N: view.length };
    }).sort((a, b) => a.MSE - b.MSE);
    const bounds = {};
    BOUND_KEYS.forEach((k) => { bounds[k] = src[k]; });
    return Object.assign({ start: view[0].Date, end: view[view.length - 1].Date }, bounds, {
      models: chosen,
      rows: view.map((r) => { const o = { Date: r.Date, Sigma_Target: r.Sigma_Target }; chosen.forEach((m) => { o[m] = r[m]; }); return o; }),
      errors,
    });
  }

  function confidenceOf(q) {
    const c = parseInt(q.get("confidence") || "99", 10);
    if (c !== 95 && c !== 99) throw new ApiError("Độ tin cậy chỉ nhận 95 hoặc 99.");
    return c;
  }
  function capitalOf(value) {
    const c = Number(value === null || value === undefined || value === "" ? 100000000 : value);
    if (!isFinite(c) || c < 0 || c > 1e15) throw new ApiError("Tham số không hợp lệ: capital.");
    return c;
  }

  async function risk(q) {
    const model = q.get("model") || "GRU-FIAPARCH";
    if (!MODELS.includes(model)) throw new ApiError("Tham số không hợp lệ: model.");
    const conf = confidenceOf(q);
    const capital = capitalOf(q.get("capital"));
    const period = q.get("period") || "all";
    if (!["all", "test", "live"].includes(period)) throw new ApiError("Tham số không hợp lệ: period.");
    // {model}_{conf}.json = all sessions; _test / _live = one period (built with capital = 1).
    if (period === "live" && !(await load(`risk/${model}_${conf}.json`)).live_sessions) throw new ApiError(NO_LIVE);
    const res = clone(await load(`risk/${model}_${conf}${period === "all" ? "" : "_" + period}.json`));
    res.capital = capital;
    res.series.forEach((r) => { r.VaR_VND *= capital; r.Actual_Loss_VND *= capital; });
    return res;
  }

  async function riskHybrid(q) {
    const hybrid = q.get("hybrid") || "GRU-FIAPARCH";
    if (!["GRU-APARCH", "GRU-GARCH", "GRU-FIAPARCH"].includes(hybrid)) throw new ApiError("Tham số không hợp lệ: hybrid.");
    const src = await load(`hybrid/${hybrid}.json`);
    const base = src.baseline_model;
    let row = src.series[src.series.length - 1];
    const date = q.get("date");
    if (date) {
      row = src.series.find((r) => r.Date === date);
      if (!row) throw new ApiError("Ngày đã chọn không có dự báo (chỉ từ phiên đầu tập Test đến phiên mới nhất).");
    }
    return Object.assign({}, src, {
      date: row.Date, baseline: row[base], value: row[hybrid], correction: row[hybrid] - row[base], sigma_target: row.Sigma_Target,
      row_period: src.live_start && row.Date >= src.live_start ? "live" : "test",
    });
  }

  async function forecastAt(cutoff) {
    const [meta, fc] = await Promise.all([loadMeta(), load("forecast.json")]);
    const valEnd = meta.splits.validation_end;
    let key = fc.dates[fc.dates.length - 1];
    if (cutoff) {
      if (!isoOk(cutoff)) throw new ApiError(`Ngày cutoff không hợp lệ: ${cutoff}`);
      if (cutoff < valEnd) throw new ApiError(`Ngày cutoff phải từ ${dmy(valEnd)} (hết Validation) trở về sau.`);
      const eligible = fc.dates.filter((d) => d <= cutoff);
      key = eligible[eligible.length - 1];
    }
    const item = fc.items[key];
    const rows = item.rows.map((r) => {
      const o = {};
      fc.columns.forEach((c, i) => { o[c] = r[i]; });
      o.Family = FAMILIES[o.Model];
      return o;
    });
    return { meta, key, item, rows, last: fc.dates[fc.dates.length - 1] };
  }

  async function forecast(form) {
    if (form && form.get && form.get("file")) {
      throw new ApiError("Bản web công khai không nhận file; phiên mới được cập nhật tự động qua GitHub Actions.");
    }
    const cutoff = form && form.get ? form.get("cutoff") : null;
    const { meta, key, item, rows, last } = await forecastAt(cutoff);
    return {
      rows, mu: item.mu, cutoff: key, requested_cutoff: cutoff || null, base_end: last,
      available_end: last, uploaded_sessions: 0, sessions_used: item.sessions_used,
    };
  }

  async function forecastHistory(q) {
    const n = Math.max(2, Math.min(250, parseInt(q.get("n") || "60", 10)));
    const cutoff = q.get("cutoff");
    const [meta, fc] = await Promise.all([loadMeta(), load("forecast.json")]);
    let dates = fc.dates;
    if (cutoff) {
      if (!isoOk(cutoff)) throw new ApiError(`Ngày cutoff không hợp lệ: ${cutoff}`);
      if (cutoff < meta.splits.validation_end) throw new ApiError(`Ngày cutoff phải từ ${dmy(meta.splits.validation_end)} (hết Validation) trở về sau.`);
      dates = dates.filter((d) => d <= cutoff);
    }
    return { columns: fc.columns, items: dates.slice(-n).map((d) => ({ cutoff: d, mu: fc.items[d].mu, rows: fc.items[d].rows })) };
  }

  async function journeyAt(q) {
    const index = await load("journey/index.json");
    const date = q.get("date") || index.dates[0].date;
    if (!index.dates.some((d) => d.date === date)) throw new ApiError("Bản web công khai chỉ có sẵn các phiên minh hoạ trong danh sách.");
    return load(`journey/${date}.json`);
  }

  async function forecastVar(body) {
    const meta = await loadMeta();
    if (!(body.sigma > 0) || !(body.capital >= 0) || body.capital > 1e15 || ![95, 99].includes(body.confidence)) {
      throw new ApiError("Tham số VaR không hợp lệ.");
    }
    const threshold = body.mu + meta.z[String(body.confidence)] * body.sigma;   // = calculate_var
    return { threshold, var_vnd: Math.max(0, body.capital * -Math.expm1(threshold)), confidence: body.confidence };
  }

  async function dataStatus(fresh) {
    return Object.assign({ built_at: (await loadMeta(fresh)).built_at }, (await loadMeta()).update);
  }

  async function worker(path, method) {
    if (!CFG.workerUrl) throw new ApiError("Nút cập nhật chưa được cấu hình (thiếu Cloudflare Worker).");
    let res;
    try {
      res = await fetch(CFG.workerUrl + path, { method: method || "GET", headers: { Accept: "application/json" } });
    } catch (e) {
      throw new ApiError("Không kết nối được dịch vụ cập nhật. Thử lại sau.", 503);
    }
    const body = await res.json().catch(() => ({}));
    if (!res.ok) throw new ApiError(body.error || `Dịch vụ cập nhật lỗi (${res.status}).`, res.status);
    return body;
  }

  /** After the update workflow committed new data, wait until the rebuilt site is live. */
  async function sync() {
    const before = await loadMeta();
    const deadline = Date.now() + 15 * 60 * 1000;
    while (Date.now() < deadline) {
      const now = await loadMeta(true);
      if (now.built_at !== before.built_at) {
        const changed = now.update.history_end !== before.update.history_end;
        return Object.assign({ synced: true, changed, built_at: now.built_at }, now.update, {
          message: changed ? `Đã cập nhật dữ liệu đến ${dmy(now.update.history_end)}.` : "Dữ liệu đã là mới nhất.",
        });
      }
      await new Promise((r) => setTimeout(r, 10000));
    }
    throw new ApiError("Trang web chưa được dựng lại xong. Tải lại trang sau ít phút.", 504);
  }

  async function handle(url, options) {
    const u = new URL(url, location.origin);
    const q = u.searchParams;
    const method = (options && options.method) || "GET";
    const body = options && options.body;
    const json = () => (typeof body === "string" ? JSON.parse(body) : {});
    switch (`${method} ${u.pathname}`) {
      case "GET /api/health": return { ready: true, loading: false, error: null, versions: {} };
      case "GET /api/meta": return loadMeta();
      case "GET /api/overview": return load("overview.json");
      case "GET /api/market": return market(q);
      case "GET /api/historical": return historical(q);
      case "GET /api/evaluation": return load("evaluation.json");
      case "GET /api/risk": return risk(q);
      case "GET /api/risk/hybrid": return riskHybrid(q);
      case "POST /api/forecast": return forecast(body);
      case "POST /api/forecast/var": return forecastVar(json());
      case "GET /api/forecast/history": return forecastHistory(q);
      case "GET /api/journey/dates": return load("journey/index.json");
      case "GET /api/journey": return journeyAt(q);
      case "POST /api/assistant": return window.VRAssistant.answer(json(), { load, loadMeta, forecastAt, ApiError });
      case "GET /api/data/status": return dataStatus(false);
      case "POST /api/data/refresh": return worker("/refresh", "POST");
      case "GET /api/data/refresh/status": return worker("/status?since=" + encodeURIComponent(q.get("since") || ""));
      case "POST /api/data/sync": return sync();
      default: throw new ApiError("Không tìm thấy.", 404);
    }
  }

  window.VRStatic = { handle, ApiError };
})();
