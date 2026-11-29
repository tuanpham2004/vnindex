/**
 * VN-Risk AI price-update relay (Cloudflare Worker).
 *
 * The static site cannot hold a GitHub token, so this worker keeps it as a secret and exposes
 * two small endpoints to the site:
 *   POST /refresh          start the "Update prices" workflow (at most once per COOLDOWN)
 *   GET  /status?since=ISO latest manual run: status, conclusion and whether data changed
 *
 * Bindings: DISPATCH_TOKEN (secret, fine-grained, Actions: read & write on REPO only),
 *           REPO, WORKFLOW, BRANCH, ALLOWED_ORIGIN (vars).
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

export default {
  async fetch(request, env) {
    const origin = request.headers.get("Origin") || "";
    const h = cors(env, origin);
    const url = new URL(request.url);
    if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: h });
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

      if (request.method === "GET" && url.pathname === "/") return json({ ok: true, repo: env.REPO }, 200, h);
      return json({ error: "Không tìm thấy." }, 404, h);
    } catch (err) {
      return json({ error: "Không kết nối được GitHub. Thử lại sau." }, 502, h);
    }
  },
};
