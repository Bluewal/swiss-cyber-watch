/* Swiss Cyber Watch: start-up and live updates. */
"use strict";

// The feed's tabs that do not fit: an arrow on the side where there are more.
function tabEdges() {
  const chips = $("chips"), rest = chips.scrollWidth - chips.clientWidth - chips.scrollLeft;
  $("tabs").classList.toggle("more-l", chips.scrollLeft > 4);
  $("tabs").classList.toggle("more-r", rest > 4);
}

function bind() {
  bindBand();
  bindFind();
  $("chips").addEventListener("scroll", tabEdges, { passive: true });
  window.addEventListener("resize", tabEdges);
  document.querySelectorAll("#tabs .edge").forEach((b) => b.addEventListener("click", () => {
    const chips = $("chips"), way = b.classList.contains("next") ? 1 : -1;
    chips.scrollBy({ left: way * chips.clientWidth * .75, behavior: REDUCED ? "auto" : "smooth" });
  }));
  document.querySelectorAll(".periods button").forEach((b) => b.addEventListener("click", () => {
    const days = Number(b.dataset.days);
    if (days === state.days) return;
    state.days = days; state.incDay = null;
    easePanel($("h-incidents").closest(".grid"), renderPeriod);
  }));
  document.querySelectorAll("#radar-pick button").forEach((b) => b.addEventListener("click", () => {
    const span = Number(b.dataset.span);
    if (span === state.radar) return;
    state.radar = span;
    easePanel(b.closest("section"), renderRadar);
  }));
  $("f-swiss").addEventListener("change", (e) => { state.swiss = e.target.checked; state.shown = PAGE; refilter(e.target); });
  $("f-source").addEventListener("change", (e) => { state.source = e.target.value; state.shown = PAGE; refilter(e.target); });
  let timer;
  $("f-search").addEventListener("input", (e) => {
    clearTimeout(timer);
    timer = setTimeout(() => { state.q = e.target.value; state.shown = PAGE; renderFeed(ITEMS); }, 150);
  });
  document.querySelector(".inc-panel").addEventListener("click", holdSide, true);
  window.addEventListener("resize", freeSide);
  $("inc-more").addEventListener("click", () => {
    if (!FIND && state.incDay) { pickLogDay(null); return; }  // "show the whole week"
    const before = document.querySelectorAll("#incidents .inc-row").length;
    if (FIND) SHOWN = (SHOWN || FIRST_FOUND) < foundHere().length ? (SHOWN || FIRST_FOUND) + 20 : 0;
    state.incOpen = FIND ? SHOWN > 0 : !state.incOpen;
    renderIncidents(inPeriod(ITEMS));
    // Closed from the end of a long list: back to its start, not to whatever now stands at that height.
    const panel = $("h-incidents").closest("section");
    if (!state.incOpen && $("h-incidents").getBoundingClientRect().top < 72) panel.scrollIntoView({ block: "start", behavior: "instant" });
    // The rows added come in one after another; those already there stay still.
    [...document.querySelectorAll("#incidents .inc-row")].slice(before).forEach((row, i) => {
      row.classList.add("row-in");
      row.style.setProperty("--i", Math.min(i, 12));
    });
  });
  $("more").addEventListener("click", () => { state.shown += PAGE; renderFeed(ITEMS); });
}

/* ---------------------------------------------------------------- live updates */

// The data is published after every collection (every 30 minutes). An open page checks for a newer run
// every few minutes while it is visible, and at once when it becomes visible again, then redraws itself
// with the new data. Not under the reader's eyes: it waits until the page is scrolled to the top, has
// been left alone for a minute, or is in a background tab. A page open for more than a day reloads
// instead, to pick up a new version of the site too.
// SETTLE_MS: a run's files reach every Cloudflare location within a few minutes of each other (KV is
// eventually consistent); a new run is applied only once its files have settled, so the page never mixes
// the new meta.json with the previous items.
const CHECK_MS = 5 * 60e3, IDLE_MS = 60e3, SETTLE_MS = 6 * 60e3, RELOAD_AFTER_MS = 24 * 3600e3, LOADED_AT = Date.now();
let pendingMeta = null, checking = false, lastActivity = Date.now();

function quietMoment() {
  return document.hidden || window.scrollY < 200 || Date.now() - lastActivity > IDLE_MS;
}

async function checkForUpdate() {
  if (document.hidden || checking) return;
  checking = true;
  try {
    const meta = await getJSON("data/meta.json", null);
    // A page that opened without its articles or its figures takes the current run, without waiting for a newer one.
    const shown = ITEMS.length && STATS.periods ? Date.parse(META.generated || "") : NaN;
    if (meta && Date.parse(meta.generated) > (Number.isFinite(shown) ? shown : 0)) {
      const age = Date.now() - Date.parse(meta.generated);
      if (age < SETTLE_MS) {
        setTimeout(checkForUpdate, SETTLE_MS - age + 5e3);
        return;
      }
      pendingMeta = meta;
      await applyUpdate();
    }
  } finally {
    checking = false;
  }
}

// Places of the incident stories a live update brought (renderMap sends a wave from each).
const ARRIVED = new Set();
const incidentStories = () => new Set(clusters(ITEMS.filter((i) => i.swiss)).filter((c) => c.latest.category === "incident")
  .map((c) => c.items[0].cluster));

async function applyUpdate() {
  if (!pendingMeta || !quietMoment()) return;
  if (Date.now() - LOADED_AT > RELOAD_AFTER_MS) { location.reload(); return; }
  const meta = pendingMeta;
  pendingMeta = null;
  const [items, stats, radar, reports] = await Promise.all([
    getJSON("data/items.json", null), getJSON("data/stats.json", null), getJSON("data/radar.json", RADAR),
    getJSON("data/ofcs-reports.json", REPORTS),
  ]);
  if (!Array.isArray(items) || !stats) return;  // keep what is shown; the next check tries again
  const before = incidentStories();
  ITEMS = items; STATS = stats; META = meta; RADAR = radar; REPORTS = reports;
  addExtraPlaces();
  for (const c of clusters(ITEMS.filter((i) => i.swiss))) {
    if (c.latest.category === "incident" && !before.has(c.items[0].cluster)) storyPlaces(c).forEach((n) => ARRIVED.add(n));
  }
  if (document.hidden) {
    hiddenArrivals += [...clusters(ITEMS.filter((i) => i.swiss))]
      .filter((c) => c.latest.category === "incident" && !before.has(c.items[0].cluster)).length;
    if (hiddenArrivals) document.title = `(${hiddenArrivals}) ${BASE_TITLE}`;
  }
  if (INCIDENTS) await loadIncidents();  // the search, once used, answers from the new data too
  loadSeen();
  renderStatus();
  renderSources();
  renderRansomware();
  render();
  renderBand();
  renderClaimBand();
}

function watchForUpdates() {
  for (const type of ["scroll", "pointerdown", "keydown"]) {
    window.addEventListener(type, () => {
      lastActivity = Date.now();
      if (pendingMeta && window.scrollY < 200) applyUpdate();
    }, { passive: true });
  }
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) applyUpdate();
    else {
      // Back on the tab: the count in its title has done its job.
      hiddenArrivals = 0; document.title = BASE_TITLE;
      checkForUpdate();
    }
  });
  setInterval(() => (pendingMeta ? applyUpdate() : checkForUpdate()), CHECK_MS);
  // An update waiting for a quiet moment: retried as soon as the page has been left alone long enough.
  setInterval(() => { if (pendingMeta) applyUpdate(); }, IDLE_MS / 2);
}

async function init() {
  await window.LANG_READY;  // nothing to wait for in English (js/lang.js)
  bind();
  boot();
  sourcesLink();
  let placesData;
  [ITEMS, STATS, META, placesData, RADAR, REPORTS] = await Promise.all([
    getJSON("data/items.json", []), getJSON("data/stats.json", {}), getJSON("data/meta.json", {}), getJSON("data/places.json", {}),
    getJSON("data/radar.json", null), getJSON("data/ofcs-reports.json", null),
  ]);
  setPlaces(placesData);
  state.place = placeFromHash();
  window.addEventListener("hashchange", () => {
    const id8 = incidentFromHash();
    if (findFromHash()) return;
    if (id8) focusIncident(id8); else selectPlace(placeFromHash(), true);
  });
  if (!Array.isArray(ITEMS)) ITEMS = [];
  if (/^#find-/.test(location.hash)) LIGHT.opened = true;  // opened on a search: the map answers it, nothing plays
  loadSeen();
  renderStatus();
  renderSources();
  renderRansomware();
  render();
  renderBand();
  renderClaimBand();
  FIRST_RENDER_DONE = true;
  findFromHash();
  if (state.place) $("h-feed").scrollIntoView({ block: "start" });
  setInterval(renderStatus, 60e3);
  watchForUpdates();
  // The incident list is fitted to the map's height: measured again once the web fonts are in.
  if (document.fonts) document.fonts.ready.then(() => { if (!NARROW) renderIncidents(inPeriod(ITEMS)); slidePicks(); tabEdges(); sourcesFromHash(); });
  // A link to one incident: opened once the list has its final layout (fonts in).
  const linked = incidentFromHash();
  if (linked) (document.fonts ? document.fonts.ready : Promise.resolve()).then(() => focusIncident(linked));
  // Redraw charts only when the width really changes (mobile browsers fire resize while scrolling).
  let resize, lastWidth = window.innerWidth;
  window.addEventListener("resize", () => {
    clearTimeout(resize);
    resize = setTimeout(() => {
      if (window.innerWidth === lastWidth) return;
      lastWidth = window.innerWidth;
      settle();
      slidePicks();
      renderRansomware(); renderRadar(); renderReports(); renderIncidents(inPeriod(ITEMS));
    }, 200);
  });
}

// The light theme was removed on 19.12.2026: forget a choice a reader had kept (nothing else used it).
try { localStorage.removeItem("scw-theme"); } catch (e) { /* storage off */ }

document.addEventListener("DOMContentLoaded", init);
