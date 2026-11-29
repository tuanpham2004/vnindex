/* Offline research assistant for the static site.
   Line-by-line port of app/services/assistant.py (plain, retrieve, route, run, format_answer).
   Tool data comes from data/assistant.json and data/forecast.json, built by the Python code;
   scripts/check_static.py verifies that answers match the Python output exactly. */
(function () {
  "use strict";
  const MODELS = ["GARCH", "APARCH", "FIAPARCH", "LSTM", "GRU", "GRU-APARCH", "GRU-GARCH", "GRU-FIAPARCH"];
  const P_COLS = ["Binomial_p", "Kupiec_p", "Independence_p", "Conditional_Coverage_p"];
  const OFFLINE_FALLBACK = "Chế độ nội bộ chưa hiểu hoặc không hỗ trợ câu hỏi này. Hãy chọn câu gợi ý, nhập vốn và mô hình " +
    "ở phần thiết lập, hoặc dùng chế độ AI. Hệ thống không dự báo chiều giá hay mặc định dự báo thị trường hôm nay.";

  // ---------- Python formatting helpers ----------
  function pyFixed(v, d) { return v.toFixed(d); }
  function pyPct(v, d) { return (v * 100).toFixed(d) + "%"; }                  // f"{v:.{d}%}"
  function pyG(v, p) {                                                         // f"{v:.{p}g}"
    if (v === 0) return "0";
    if (!isFinite(v)) return String(v);
    const [mant, expStr] = v.toExponential(p - 1).split("e");
    const exp = parseInt(expStr, 10);
    const strip = (s) => (s.includes(".") ? s.replace(/0+$/, "").replace(/\.$/, "") : s);
    if (exp >= -4 && exp < p) return strip(v.toFixed(Math.max(0, p - 1 - exp)));
    return strip(mant) + "e" + (exp < 0 ? "-" : "+") + String(Math.abs(exp)).padStart(2, "0");
  }
  function pyComma0(v) {                                                       // f"{v:,.0f}"
    const s = Math.abs(v).toFixed(0).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
    return (v < 0 && Number(Math.abs(v).toFixed(0)) !== 0 ? "-" : "") + s;
  }
  const fmtPct = (v) => (v === null || v === undefined ? "—" : pyPct(v, 4));

  // ---------- assistant.py ----------
  function plain(s) {
    return s.toLowerCase().replace(/đ/g, "d").normalize("NFD").replace(/\p{Mn}/gu, "");
  }
  const words = (s) => s.match(/[a-z0-9]+/g) || [];

  function retrieve(question, NOTES) {
    const w = new Set(words(plain(question)));
    const overlap = (n) => n[1].split(" ").filter((t) => w.has(t)).length;
    const anyOverlap = (n) => n[1].split(" ").some((t) => w.has(t));
    const ranked = NOTES.map((n, i) => ({ n, i, k: overlap(n) })).sort((a, b) => b.k - a.k || a.i - b.i).map((x) => x.n);
    const hits = ranked.slice(0, 3).filter(anyOverlap).map((n) => n[2]);
    return hits.length ? hits : [NOTES[NOTES.length - 1][2]];
  }

  function route(question, NOTES, model, confidence, capital, split, metric) {
    model = model || "ALL"; confidence = confidence || 99; capital = capital === undefined ? 100000000 : capital;
    split = split || "Test"; metric = metric || "MSE";
    const q = plain(question).replace(/–/g, "-").replace(/—/g, "-");
    const found = q.match(/(?<![a-z0-9])(?:gru\s*-\s*fiaparch|gru\s*-\s*aparch|gru\s*-\s*garch|fiaparch|aparch|garch|lstm|gru)(?![a-z0-9])/g) || [];
    const names = [...new Set(found.map((x) => x.replace(/\s+/g, "").toUpperCase()))];
    if (names.length) model = names.length === 1 ? names[0] : "ALL";
    if (/95\s*%?/.test(q)) confidence = 95;
    if (/99\s*%?/.test(q)) confidence = 99;
    const money = q.match(/(?<!\d)(\d+(?:[.,]\d+)?)\s*(ty|trieu|nghin|ngan)\b/);
    if (money) capital = parseFloat(money[1].replace(",", ".")) * { ty: 1e9, trieu: 1e6, nghin: 1e3, ngan: 1e3 }[money[2]];
    if (q.includes("validation")) split = "Validation";
    if (q.includes("mae")) metric = "MAE";
    const has = (list) => list.some((x) => q.includes(x));
    if (has(["mua hay", "nen mua", "nen ban", "gia se tang", "gia se giam", "hom nay", "hien tai", "ngay mai", "tuan toi", "thang toi"]) ||
        /\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}\/\d{1,2}\/\d{4}\b/.test(q)) return null;
    let topic;
    if (has(["diebold", "holm", "kiem dinh dm", "dm test"])) topic = "dm";
    else if (has(["backtest", "vi pham", "kupiec", "binomial", "independence", "conditional coverage"]) ||
             (q.includes("var") && has(["so sanh", "tot hon", "tai sao", "phu hop", "tot nhat"]))) topic = "backtest";
    else if (q.includes("var") && has(["bao nhieu", "tinh", "von", "dau tu", "t+1", "phien tiep", "99", "95"])) {
      if (!money && /\d[\d., ]*\s*(?:vnd|dong|vốn)/.test(q)) return null;
      topic = "var";
    } else if (has(["mse", "mae", "tot nhat", "chinh xac nhat", "xep hang", "diem so"])) topic = "scores";
    else if (q.includes("lambda") && has(["bao nhieu", "bang may", "gia tri"])) topic = "config";
    else if (has(["hieu chinh", "residual", "phan du"]) && has(["bao nhieu", "t+1", "phien tiep"])) topic = "hybrid";
    else if (has(["t+1", "phien tiep", "du bao bao nhieu"]) || (q.includes("volatility") && q.includes("bao nhieu"))) topic = "forecast";
    else {
      const w = new Set(words(q));
      if (NOTES.some((n) => n[1].split(" ").some((t) => w.has(t)))) topic = "knowledge";
      else return null;
    }
    return { topic, model, confidence, capital, split, metric, question };
  }

  function run(args, tools) {
    const { topic, model, confidence, split, metric, question } = args;
    if (![...MODELS, "ALL"].includes(model) || ![95, 99].includes(confidence) || !["Test", "Validation"].includes(split) || !["MSE", "MAE"].includes(metric)) {
      throw new tools.ApiError("Tham số không hợp lệ.");
    }
    const capital = Number(args.capital);
    if (!(capital >= 0 && capital <= 1e15)) throw new tools.ApiError("Vốn phải từ 0 đến 10^15 VND.");
    const data = tools.data;
    const byModel = (rows, f) => (model === "ALL" ? rows : rows.filter(f));
    if (topic === "knowledge") return { topic, notes: retrieve(question, data.notes), source: "Ghi chú truy xuất từ notebook, không phải toàn văn khóa luận." };
    if (topic === "scores") {
      const d = data.scores[`${split}|${metric}`];
      return Object.assign({}, d, { rows: byModel(d.rows, (r) => r.Model === model) });
    }
    if (topic === "backtest") {
      const d = data.backtest[String(confidence)];
      return Object.assign({}, d, { rows: byModel(d.rows, (r) => r.Model === model) });
    }
    if (topic === "dm") return Object.assign({}, data.dm, { rows: byModel(data.dm.rows, (r) => r.Reference === model || r.Better_Model === model) });
    if (topic === "config") return data.config;
    // forecast / var / hybrid
    const f = tools.forecast;
    let rows = f.rows.map((r) => ({ Model: r.Model, Sigma: r.Sigma, Baseline: r.Baseline, Residual: r.Residual, Lambda: r.Lambda }));
    if (model !== "ALL") rows = rows.filter((r) => r.Model === model);
    if (topic === "hybrid") rows = rows.filter((r) => r.Model.startsWith("GRU-"));
    if (topic === "var") {
      const z = tools.meta.z[String(confidence)];
      rows.forEach((r) => { r.VaR_Threshold = f.mu + z * r.Sigma; r.VaR_VND = capital * Math.max(0, -Math.expm1(r.VaR_Threshold)); });
    }
    return {
      topic, cutoff: f.cutoff, mu: f.mu, confidence, capital, rows,
      source: "app/services/prediction.py + models/ + data/market_data.csv hoặc dữ liệu bổ sung",
      note: "Dự báo phiên ngay sau cutoff; không dự báo chiều giá. VaR một phiên, giả định chuẩn, khoản đầu tư mô phỏng bám VN-Index.",
    };
  }

  function formatAnswer(d) {
    const topic = d.topic, rows = d.rows || [];
    let lines = [];
    if (topic === "knowledge") lines = d.notes.slice();
    else if (topic === "config") {
      lines = ["Lookback: " + d.config.lookback + " phiên; " + d.config.features.length + " đặc trưng."]
        .concat(d.lambdas.map((r) => `- ${r.Hybrid}: λ = ${pyFixed(r.Lambda, 2)}`));
    } else if (topic === "scores") {
      if (rows.length) {
        lines = [`Tập ${d.split}, xếp theo ${d.metric} tăng dần (N=${rows[0].N}). Mô hình đứng đầu trong phạm vi hiển thị: **${rows[0].Model}**.`]
          .concat(rows.map((r) => `- ${r.Model}: MSE=${pyG(r.MSE, 8)}; MAE=${pyG(r.MAE, 8)}`));
      }
      lines.push("Sai số thấp hơn không tự chứng minh khác biệt có ý nghĩa thống kê hay VaR tốt hơn.");
    } else if (topic === "backtest") {
      lines = [`VaR ${d.confidence}% trên Test ${d.period[0]}–${d.period[1]}.`];
      for (const r of rows) {
        const tests = P_COLS.map((p) => (r[p] !== null && r[p] !== undefined ? `${p}: ${pyG(r[p], 6)} (${r[p + "_Decision"]})` : `${p}: không đủ điều kiện`)).join("; ");
        lines.push(`- **${r.Model}**: ${r.Hits}/${r.N} vi phạm (kỳ vọng ${pyFixed(r.Expected_Hits, 1)}); ${tests}.`);
      }
      lines.push("Không bác bỏ H0 không đồng nghĩa mô hình chắc chắn đúng.");
    } else if (topic === "dm") {
      lines = [d.note].concat(rows.map((r) => `- ${r.Better_Model} so với ${r.Reference}: DM=${pyFixed(r.DM, 4)}; Holm p=${pyG(r.P_Holm, 6)}; ${r.Significant ? "bác bỏ H0" : "không bác bỏ H0"} (5%).`));
    } else {
      lines = [`Dự báo phiên giao dịch liền sau **${d.cutoff}**; mu = ${fmtPct(d.mu)}.`];
      if (topic === "var") lines.push(`VaR ${d.confidence}%, vốn mô phỏng ${pyComma0(d.capital)} VND.`);
      for (const r of rows) {
        let line = `- **${r.Model}**: sigma=${fmtPct(r.Sigma)}`;
        if (topic === "var") line += `; ngưỡng log-return=${fmtPct(r.VaR_Threshold)}; VaR=${pyComma0(r.VaR_VND)} VND`;
        if (topic === "hybrid") line += `; baseline=${fmtPct(r.Baseline)}; residual=${fmtPct(r.Residual)} (điểm %); λ=${pyFixed(r.Lambda, 2)}`;
        lines.push(line);
      }
      lines.push(d.note + " VaR không phải lỗ tối đa.");
    }
    if (!rows.length && ["scores", "dm", "hybrid", "backtest"].includes(topic)) lines.push("Không có bản ghi phù hợp.");
    return { answer: lines.join("\n\n"), sources: [d.source] };
  }

  /** Same contract as POST /api/assistant (offline mode). */
  async function answer(body, api) {
    if (body.mode === "llm") throw new api.ApiError("Bản web công khai chỉ hỗ trợ chế độ nội bộ.");
    const question = String(body.question || "").trim();
    if (!question || question.length > 3000) throw new api.ApiError("Tham số không hợp lệ: question.");
    const [meta, data, fc] = await Promise.all([api.loadMeta(), api.load("assistant.json"), api.forecastAt(body.cutoff || null)]);
    const forecast = { cutoff: fc.key, mu: fc.item.mu, rows: fc.rows };
    const capital = body.capital === undefined ? 100000000 : Number(body.capital);
    const args = route(question, data.notes, body.model || "ALL", body.confidence || 99, capital, body.split || "Test", body.metric || "MSE");
    if (!args) return { answer: OFFLINE_FALLBACK, sources: [], evidence: [], mode: "offline", cutoff: fc.key, understood: false };
    const result = run(args, { data, forecast, meta, ApiError: api.ApiError });
    const out = formatAnswer(result);
    return { answer: out.answer, sources: out.sources, evidence: [result], mode: "offline", cutoff: fc.key, understood: true };
  }

  window.VRAssistant = { answer, route, plain, pyG, pyComma0 };
})();
