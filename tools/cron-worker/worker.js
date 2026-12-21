// Cloudflare Worker with a Cron Trigger that starts the "Collect and deploy" workflow.
// GitHub's own schedule is best-effort (runs can be delayed or dropped), so this is the clock.
// Cron Trigger (set in the dashboard: Workers & Pages > swiss-cyber-watch-cron > Settings > Triggers):
// "17,47 * * * *", every 30 minutes. site/js/core.js (RUN_EVERY_MIN, RUN_MINUTE) and collector/collect.py
// (SLOT_MIN) assume this schedule.
// Second Cron Trigger "45 5,6 * * *": the morning digest on X (.github/workflows/digest.yml), at 07:45 in
// Zurich, every day. Cron Triggers run in UTC: both 05:45 and 06:45 UTC fire, and only the one that
// is 07:45 in Zurich (winter or summer time) starts the workflow.
// Secret GH_TOKEN: fine-grained token, this repository only, permission "Actions: Read and write".
const WORKFLOWS = "https://api.github.com/repos/Bluewal/swiss-cyber-watch/actions/workflows";
const DISPATCH = `${WORKFLOWS}/collect.yml/dispatches`;
const DIGEST_CRON = "45 5,6 * * *";

// Hour in Zurich, whatever the season.
const zurichHour = (t) => Number(new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/Zurich", hour: "2-digit", hourCycle: "h23" })
  .formatToParts(new Date(t)).find((p) => p.type === "hour").value);

async function dispatch(url, env, inputs) {
  return fetch(url, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${env.GH_TOKEN}`,
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "User-Agent": "swiss-cyber-watch-cron",
    },
    body: JSON.stringify(inputs ? { ref: "main", inputs } : { ref: "main" }),
  });
}

export default {
  async scheduled(event, env) {
    if (event.cron === DIGEST_CRON) {
      if (zurichHour(event.scheduledTime) !== 7) return;
      const res = await dispatch(`${WORKFLOWS}/digest.yml/dispatches`, env, { dry_run: "false" });  // a timed run: posts unless X_DIGEST is "off"
      if (res.status !== 204) throw new Error(`digest dispatch failed: HTTP ${res.status} ${(await res.text()).slice(0, 200)}`);
      return;
    }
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
