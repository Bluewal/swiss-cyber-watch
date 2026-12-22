/* Swiss Cyber Watch: the top of the page: the ticker, the status of the collection, the run gauge and the opening. */
"use strict";

// On a touch screen, the ticker stops while a finger rests on it and for 3 seconds after, to read a title
// (on a mouse, hover does it: style.css). Text that moves for more than 5 seconds can be paused (WCAG 2.2.2).
let tickerTimer = 0;
function tickerTouch() {
  const box = document.querySelector(".ticker");
  if (!box || box.dataset.touch) return;
  box.dataset.touch = "1";
  box.addEventListener("touchstart", () => { clearTimeout(tickerTimer); box.classList.add("held"); }, { passive: true });
  const release = () => { clearTimeout(tickerTimer); tickerTimer = setTimeout(() => box.classList.remove("held"), 3000); };
  box.addEventListener("touchend", release, { passive: true });
  box.addEventListener("touchcancel", release, { passive: true });
}

function renderTicker() {
  tickerTouch();
  const track = $("ticker");
  track.replaceChildren();
  const recent = clusters(ITEMS.filter((i) => i.swiss && i.category !== "other"))
    .sort((a, b) => b.newest.published.localeCompare(a.newest.published)).slice(0, 12);
  // Unchanged after a live update: left running, so the scrolling text does not jump back to the start.
  const sig = recent.map((c) => c.latest.link + c.latest.title).join("|");
  if (track.dataset.sig === sig) return;
  track.dataset.sig = sig;
  const cls = { incident: "", law: "law", advisory: "adv", policy: "pol" };
  for (const c of recent) {
    const href = safeHref(c.latest.link);
    const node = href ? el("a", { href, rel: "noopener noreferrer", class: cls[c.latest.category] || "" })
                      : el("span", { class: cls[c.latest.category] || "" });
    node.append(el("b", { text: (TAG_LABEL[c.latest.category] || "").toUpperCase() }), c.latest.title);
    track.append(node);
  }
  track.style.animationDuration = `${Math.max(40, recent.length * 9)}s`;
}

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

// "yesterday 18:40", "18:40" today, "16 Dec" before.
function visitLabel(t) {
  const d = new Date(t), hm = d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  if (dayKey(t) === dayKey(Date.now())) return hm;
  if (dayKey(t) === dayKey(Date.now() - 86400e3)) return "yesterday";  // no time: the line was cut, on a computer too
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "short" });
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
  // it and the sources table still show every failure.
  const official = sources.filter((s) => s.kind === "official");
  const degraded = ok < total * OPERATIONAL_SHARE || official.some((s) => !s.ok);
  $("p-status").textContent = stale ? "stale" : degraded ? "degraded" : "operational";
  lamp.className = "st " + (stale || degraded ? "warn" : "ok");
  $("p-status-item").classList.toggle("warn", stale || degraded);
  // "24 sources" when all work; "23/24 sources" when some do not, in amber only when the site is degraded.
  $("p-sources").textContent = ok === total ? `${total} sources` : `${ok}/${total} sources`;
  // The sources pill opens the sources table (sourcesLink), the names of those not working on hover. Its
  // lamp follows the status rule above: one outlet down for a while is normal, not a warning.
  const down = sources.filter((s) => !s.ok).map((s) => s.name);
  $("p-sources-link").classList.toggle("warn", degraded);
  $("p-sources-link").title = down.length ? `Not working: ${down.join(", ")}. Click for the sources table.` : "All sources working. Click for the sources table.";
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
