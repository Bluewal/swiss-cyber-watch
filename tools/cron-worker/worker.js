// Cloudflare Worker with a Cron Trigger that starts the "Collect and deploy" workflow.
// GitHub's own schedule is best-effort (runs can be delayed or dropped), so this is the clock.
// Secret GH_TOKEN: fine-grained token, this repository only, permission "Actions: Read and write".
const DISPATCH = "https://api.github.com/repos/Bluewal/swiss-cyber-watch/actions/workflows/collect.yml/dispatches";

export default {
  async scheduled(event, env) {
    const res = await fetch(DISPATCH, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.GH_TOKEN}`,
        Accept: "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "swiss-cyber-watch-cron",
      },
      body: JSON.stringify({ ref: "main" }),
    });
    // 204 = accepted. Anything else is logged and fails the invocation (visible in the Worker's logs).
    if (res.status !== 204) throw new Error(`dispatch failed: HTTP ${res.status} ${(await res.text()).slice(0, 200)}`);
  },
  // No public endpoint: any HTTP request gets a 404.
  async fetch() {
    return new Response("Not found", { status: 404 });
  },
};
