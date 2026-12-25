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
    $("p-status").textContent = "no data";
    lamp.className = "st warn";
    $("p-status-item").classList.add("warn");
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
  document.querySelector(".brand .dot").classList.toggle("warn", stale || degraded);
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
  $("p-now").title = `Last collection ${updatedLabel(META.generated)}${nextLabel(due)}`;
  runGauge(Date.parse(META.generated), due);
  quietSources();
}

// The time to the next collection, as a line of light along the foot of the title bar: it goes from the
// last run to the next one. Drawn by a CSS animation started once per run (smooth, no timer); with reduced
// motion, set once a minute by renderStatus. Hidden when no run is announced (late or failed).
function runGauge(gen, due) {
  const host = $("id-bar");
  let bar = host.querySelector(".run-gauge");
  if (!bar) { bar = el("span", { class: "run-gauge", "aria-hidden": "true" }, el("i")); host.append(bar); }
  bar.hidden = due === null;
  if (due === null) return;
  const now = Date.now(), done = Math.min(1, Math.max(0, (now - gen) / Math.max(1, due - gen)));
  bar.classList.toggle("due", now >= due);
  bar.style.setProperty("--now", done.toFixed(3));
  if (bar.dataset.due === String(due)) return;
  bar.dataset.due = String(due);
  const fill = bar.firstChild;
  fill.style.setProperty("--from", done.toFixed(3));
  fill.style.animationDuration = `${Math.max(0, due - now)}ms, 1.6s`;  // run-fill, run-in
  fill.style.animationName = "none";
  void fill.offsetWidth;  // restart from the new run
  fill.style.animationName = "";
}

// The command in the header says what the page shows: the period, and the place picked instead of the country.
// Drawn by renderIncidents, which every change of either goes through.
let COMMAND = "", SUDO = 0;
function renderCommand() {
  const where = state.place ? `--place ${placeSlug(state.place)}` : "--country CH", days = `--days ${state.days}`;
  const line = `${where} ${days}`, was = COMMAND;
  COMMAND = line;
  if (SUDO || line === was) return;
  const arg = (text) => el("span", was && !was.includes(text) ? { class: "on", text } : { text });  // what just changed lights up
  $("typed").className = "typed";
  $("typed").replaceChildren("watch ", el("span", { class: "wide", text: "-n 1800 " }), "cyber ", arg(where), " ", arg(days));
}

// For who touches the command: sudo's own answer to those without the right. Then the command comes back.
function sudo() {
  if (SUDO) return;
  const typed = $("typed"), text = "sudo watch", wait = (ms, then) => { SUDO = setTimeout(then, ms); };
  const end = () => { SUDO = 0; COMMAND = ""; renderCommand(); };
  const answer = () => { typed.className = "typed no"; typed.textContent = "This incident will be reported."; wait(3000, end); };
  const type = (n) => { typed.textContent = text.slice(0, n); if (n < text.length) wait(70, () => type(n + 1)); else wait(600, answer); };
  type(REDUCED ? text.length : 0);
}

function boot() {
  $("cmdline").addEventListener("click", sudo);
  // The band fades in once per visit; a reload or a return from the About page shows it at once.
  let seen = false;
  try { seen = sessionStorage.getItem("scw-booted") === "1"; sessionStorage.setItem("scw-booted", "1"); } catch (e) { /* storage blocked */ }
  const band = $("idband");
  if (REDUCED || seen) band.classList.add("still");
  band.classList.add("show");
}
