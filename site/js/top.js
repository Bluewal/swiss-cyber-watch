/* Swiss Cyber Watch: the top of the page: the status of the collection, the run gauge and the opening. */
"use strict";

// When each story began: its first article among those that `keep` accepts, over all stored articles
// (a story that began before the period is a continuing one). Same rule as story_starts() in collector/stories.py.
function storyStarts(keep) {
  const out = new Map();
  for (const i of ITEMS) {
    if (!keep(i)) continue;
    const t = Date.parse(i.published);
    if (!out.has(i.cluster) || t < out.get(i.cluster)) out.set(i.cluster, t);
  }
  return out;
}

function renderStatus() {
  const lamp = $("p-status-lamp");
  if (!META.generated) {
    $("p-status").textContent = "waiting for first run";
    lamp.className = "st warn";
    return;
  }
  const sources = META.sources || [];
  const ok = sources.filter((s) => s.ok).length;
  const total = sources.length;
  const stale = Date.now() - Date.parse(META.generated) > STALE_MS;
  // One source down for one run happens all the time (a timeout, a refusal): "operational" as long as
  // OPERATIONAL_SHARE of the sources work, the federal administration included. The source count beside
  // it and the list of sources still show every failure.
  const official = sources.filter((s) => s.kind === "official");
  const degraded = ok < total * OPERATIONAL_SHARE || official.some((s) => !s.ok);
  $("p-status").textContent = stale ? "stale" : degraded ? "degraded" : "operational";
  lamp.className = "st " + (stale || degraded ? "warn" : "ok");
  $("p-status-item").classList.toggle("warn", stale || degraded);
  // "24 sources" when all work; "23/24 sources" when some do not, in amber only when the site is degraded.
  $("p-sources").textContent = ok === total ? `${total} sources` : `${ok}/${total} sources`;
  // The sources pill opens the list of sources (sourcesLink), the names of those not working on hover. Its
  // lamp follows the status rule above: one outlet down for a while is normal, not a warning.
  const down = sources.filter((s) => !s.ok).map((s) => s.name);
  $("p-sources-link").classList.toggle("warn", degraded);
  $("p-sources-link").title = down.length ? `Not working: ${down.join(", ")}. Click for the list.` : "All sources working. Click for the list.";
  $("p-updated").textContent = updatedLabel(META.generated);
  const due = nextUpdate(META.generated);
  $("p-next").textContent = nextLabel(due);
  runGauge(Date.parse(META.generated), due);
  quietSources();
}

// The time to the next collection, as a thin line under "updated … · next in …": it fills from the
// last run to the next one. Drawn by a CSS animation started once per run (smooth, no timer); with reduced
// motion, set once a minute by renderStatus. Hidden when no run is announced (late or failed).
function runGauge(gen, due) {
  const pill = document.querySelector(".id-st .now");
  if (!pill) return;
  let bar = pill.querySelector(".run-gauge");
  if (!bar) { bar = el("span", { class: "run-gauge", "aria-hidden": "true" }, el("i")); pill.append(bar); }
  bar.hidden = due === null;
  if (due === null) return;
  const now = Date.now(), done = Math.min(1, Math.max(0, (now - gen) / Math.max(1, due - gen)));
  bar.classList.toggle("due", now >= due);
  bar.style.setProperty("--now", done.toFixed(3));
  if (bar.dataset.due === String(due)) return;
  bar.dataset.due = String(due);
  const fill = bar.firstChild;
  fill.style.setProperty("--from", done.toFixed(3));
  fill.style.animationDuration = `${Math.max(0, due - now)}ms`;
  fill.style.animationName = "none";
  void fill.offsetWidth;  // restart from the new run
  fill.style.animationName = "";
}

function boot() {
  // The band fades in once per visit; a reload or a return from the About page shows it at once.
  let seen = false;
  try { seen = sessionStorage.getItem("scw-booted") === "1"; sessionStorage.setItem("scw-booted", "1"); } catch (e) { /* storage blocked */ }
  const band = $("idband");
  if (REDUCED || seen) band.classList.add("still");
  band.classList.add("show");
}
