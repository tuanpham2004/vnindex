/**
 * VN-Risk AI price-update relay (Cloudflare Worker).
 *
 * The static site cannot hold a GitHub token, so this worker keeps it as a secret and exposes
 * two small endpoints to the site:
 *   POST /refresh          start the "Update prices" workflow (at most once per COOLDOWN)
 *   GET  /status?since=ISO latest manual run: status, conclusion and whether data changed
 *
 *   POST /assistant        AI assistant (Beta): answers a question from the research context
 *                          the page sends, with Cloudflare Workers AI (no external API key)
 *
 * Bindings: DISPATCH_TOKEN (secret, fine-grained, Actions: read & write on REPO only),
 *           AI (Workers AI), REPO, WORKFLOW, BRANCH, ALLOWED_ORIGIN, AI_MODELS (vars).
 */
const COOLDOWN_SECONDS = 300;
const GITHUB = "https://api.github.com";

function cors(env, origin) {
  const allowed = (env.ALLOWED_ORIGIN || "").split(",").map((s) => s.trim()).filter(Boolean);
  const allow = allowed.includes(origin) ? origin : allowed[0] || "*";
  return {
    "Access-Control-Allow-Origin": allow,
    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type, Accept",
    "Access-Control-Max-Age": "86400",
    Vary: "Origin",
  };
}

function json(body, status, headers) {
  return new Response(JSON.stringify(body), {
    status: status || 200,
    headers: Object.assign({ "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" }, headers),
  });
}

async function github(env, path, init) {
  const res = await fetch(GITHUB + path, Object.assign({}, init, {
    headers: {
      Accept: "application/vnd.github+json",
      Authorization: `Bearer ${env.DISPATCH_TOKEN}`,
      "X-GitHub-Api-Version": "2022-11-28",
      "User-Agent": "vnindex-updater",
      "Content-Type": "application/json",
    },
  }));
  return res;
}

async function recentRuns(env) {
  const res = await github(env, `/repos/${env.REPO}/actions/workflows/${env.WORKFLOW}/runs?event=workflow_dispatch&per_page=5`);
  if (!res.ok) throw new Error(`runs ${res.status}`);
  return (await res.json()).workflow_runs || [];
}

async function changedFlag(env, run) {
  // The workflow's "Commit data" step only runs when new sessions were added.
  const res = await github(env, `/repos/${env.REPO}/actions/runs/${run.id}/jobs`);
  if (!res.ok) return null;
  for (const job of (await res.json()).jobs || []) {
    const step = (job.steps || []).find((s) => s.name === "Commit data");
    if (step) return step.conclusion === "success";
  }
  return null;
}

// ---------- AI assistant (Beta) ----------
const AI_LIMIT = { windowMs: 10 * 60 * 1000, max: 15 };   // per visitor IP, per isolate
const aiHits = new Map();
const SYSTEM = [
  "Bạn là trợ lý nghiên cứu của đồ án VN-Risk AI (dự báo độ lệch chuẩn sigma của VN-Index và VaR một phiên).",
  "Chỉ trả lời bằng tiếng Việt, ngắn gọn, rõ ràng, dùng gạch đầu dòng khi liệt kê.",
  "CHỈ dùng số liệu có trong phần NGỮ CẢNH. Không tự tạo, ước lượng hay làm tròn khác đi; nếu ngữ cảnh không có thông tin cần thiết, nói rõ là không có.",
  "Sigma và lợi suất trong ngữ cảnh đã ở dạng phần trăm. Nhắc nguồn bằng tên mục trong ngữ cảnh (ví dụ [Điểm số], [Backtest]).",
  "Không dự báo chiều tăng/giảm giá, không khuyến nghị mua bán. VaR là VaR một phiên, giả định chuẩn có điều kiện, không phải khoản lỗ tối đa.",
  "Với kiểm định: p < 0,05 thì bác bỏ H0; p ≥ 0,05 thì chỉ nói không bác bỏ H0, không nói H0 đúng.",
  "Từ chối lịch sự các yêu cầu ngoài phạm vi nghiên cứu này.",
].join(" ");

function allowAi(ip) {
  const now = Date.now();
  const list = (aiHits.get(ip) || []).filter((t) => now - t < AI_LIMIT.windowMs);
  if (list.length >= AI_LIMIT.max) { aiHits.set(ip, list); return false; }
  list.push(now);
  aiHits.set(ip, list);
  if (aiHits.size > 5000) aiHits.clear();
  return true;
}

async function askAi(env, body) {
  const question = String(body.question || "").slice(0, 1500).trim();
  const context = String(body.context || "").slice(0, 14000);
  if (!question) return { status: 422, body: { error: "Câu hỏi trống." } };
  const history = (Array.isArray(body.history) ? body.history : []).slice(-4)
    .filter((m) => m && (m.role === "user" || m.role === "assistant"))
    .map((m) => ({ role: m.role, content: String(m.content || "").slice(0, 1500) }));
  const messages = [{ role: "system", content: SYSTEM }, ...history,
    { role: "user", content: `NGỮ CẢNH (số liệu thật từ dữ liệu và mô hình đã lưu):\n${context}\n\nCÂU HỎI: ${question}` }];
  const models = String(env.AI_MODELS || "@cf/meta/llama-3.3-70b-instruct-fp8-fast").split(",").map((m) => m.trim()).filter(Boolean);
  let lastError = "";
  for (const model of models) {
    try {
      const out = await env.AI.run(model, { messages, max_tokens: 700, temperature: 0.2 });
      const text = (out && (out.response || (out.choices && out.choices[0] && out.choices[0].message && out.choices[0].message.content))) || "";
      if (text.trim()) return { status: 200, body: { answer: text.trim(), model } };
      lastError = "empty";
    } catch (err) {
      lastError = String(err && err.message || err);
      if (/limit|quota|neurons|exceeded|429/i.test(lastError)) {
        return { status: 429, body: { error: "Trợ lý AI đã dùng hết lượt miễn phí hôm nay.", quota: true } };
      }
    }
  }
  return { status: 502, body: { error: "Trợ lý AI tạm thời không phản hồi.", detail: lastError.slice(0, 120) } };
}

export default {
  async fetch(request, env) {
    const origin = request.headers.get("Origin") || "";
    const h = cors(env, origin);
    const url = new URL(request.url);
    if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: h });

    if (request.method === "POST" && url.pathname === "/assistant") {
      if (!env.AI) return json({ error: "Trợ lý AI chưa được bật trên dịch vụ." }, 503, h);
      const ip = request.headers.get("CF-Connecting-IP") || "anon";
      if (!allowAi(ip)) return json({ error: "Bạn hỏi hơi nhanh. Vui lòng thử lại sau ít phút.", limited: true }, 429, h);
      let body = {};
      try { body = await request.json(); } catch (e) { return json({ error: "Yêu cầu không hợp lệ." }, 400, h); }
      const res = await askAi(env, body);
      return json(res.body, res.status, h);
    }

    if (!env.DISPATCH_TOKEN || !env.REPO) return json({ error: "Dịch vụ cập nhật chưa được cấu hình." }, 503, h);
    const actionsUrl = `https://github.com/${env.REPO}/actions/workflows/${env.WORKFLOW}`;

    try {
      if (request.method === "POST" && url.pathname === "/refresh") {
        const runs = await recentRuns(env);
        const now = Date.now();
        const busy = runs.find((r) => r.status !== "completed" || now - Date.parse(r.created_at) < COOLDOWN_SECONDS * 1000);
        if (busy) {
          // Follow the run already started instead of starting another one.
          return json({ dispatched: false, reused: true, since: busy.created_at, actions_url: actionsUrl }, 200, h);
        }
        const since = new Date(now - 5000).toISOString().replace(/\.\d{3}Z$/, "Z");
        const res = await github(env, `/repos/${env.REPO}/actions/workflows/${env.WORKFLOW}/dispatches`, {
          method: "POST", body: JSON.stringify({ ref: env.BRANCH || "main" }),
        });
        if (res.status !== 204) return json({ error: `GitHub từ chối kích hoạt workflow (HTTP ${res.status}).` }, 502, h);
        return json({ dispatched: true, since, actions_url: actionsUrl }, 200, h);
      }

      if (request.method === "GET" && url.pathname === "/status") {
        const since = Date.parse(url.searchParams.get("since") || "") || 0;
        const runs = (await recentRuns(env)).filter((r) => Date.parse(r.created_at) >= since - 30000);
        if (!runs.length) return json({ found: false, status: "queued", conclusion: null, url: actionsUrl }, 200, h);
        const run = runs[0];
        const done = run.status === "completed" && run.conclusion === "success";
        return json({
          found: true, status: run.status, conclusion: run.conclusion, url: run.html_url,
          created_at: run.created_at, updated_at: run.updated_at, changed: done ? await changedFlag(env, run) : null,
        }, 200, h);
      }

      if (request.method === "GET" && url.pathname === "/") return json({ ok: true, repo: env.REPO, ai: Boolean(env.AI) }, 200, h);
      return json({ error: "Không tìm thấy." }, 404, h);
    } catch (err) {
      return json({ error: "Không kết nối được GitHub. Thử lại sau." }, 502, h);
    }
  },
};
