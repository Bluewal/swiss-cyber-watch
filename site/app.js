/* Swiss Cyber Watch — renders the static JSON written by the collector.
   All feed text goes through textContent: nothing from a feed is ever parsed as HTML. */
"use strict";
document.documentElement.classList.add("js");
// Chart colours are the palette's CSS variables themselves, so every colour lives in style.css
// (svg() sets them as style properties: an SVG attribute cannot hold var()).
const C = { blue: "var(--blue)", crit: "var(--crit)", warn: "var(--warn)", line: "var(--chart-line)", dim: "var(--chart-dim)" };

const CATS = [
  ["all", "All"], ["incident", "Incidents"], ["law", "Law enforcement"],
  ["advisory", "Threats & advisories"], ["policy", "Policy & government"], ["other", "Context"],
];
const TAG_LABEL = { incident: "Incident", law: "Law", advisory: "Advisory", policy: "Policy", other: "Context" };
// Feed items per page: enough to scan the latest, short enough to reach the sources and footer.
const PAGE = window.matchMedia("(max-width: 600px)").matches ? 10 : 20;
const REDUCED = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

let FEED_REFILTER = false;  // set by the feed filters (renderFeed)
// A filter picked by the reader: the list is drawn again, and the control the reader used stays where it
// was on screen (Safari does not always keep the scroll position when a list is emptied and filled).
function refilter(control) {
  const before = control.getBoundingClientRect().top;
  FEED_REFILTER = true;
  renderFeed(inPeriod(ITEMS));
  const shift = control.getBoundingClientRect().top - before;
  if (Math.abs(shift) > 1) window.scrollBy(0, shift);
}
const state = { days: 7, cat: "all", swiss: true, source: "", q: "", shown: PAGE, place: null, incOpen: false, day: null,
                target: null, targetAt: 0 };
let ITEMS = [], STATS = {}, META = {}, RADAR = null;
// The opening animations (map, bars, sparklines, counters) play once, on the first render. After that,
// a period switch, a filter or a resize updates the page calmly instead of replaying them.
let RENDERED = false;
function settle() { document.body.classList.add("calm"); }
let switchTimer = null;
/* "New since your last visit". The browser keeps one record, the time of the visit before this one, and
   nothing else; it is never sent anywhere. A visit ends after 30 minutes away, so a reload keeps the marks;
   it also ends an hour after it began, so a page kept open and used all day does not keep marking what came
   since the morning (21.12.2026: "since your visit at 14:01" still shown at 16:51, after many reloads).
   The about page has a button that turns it off and forgets the record. */
const VISIT_KEY = "scw-visit", VISIT_OFF_KEY = "scw-new-off", VISIT_GAP_MS = 30 * 60e3, VISIT_MAX_MS = 60 * 60e3;
const VISIT = (() => {
  const out = { prev: null, off: false, touched: 0, start: 0, started: false };
  try {
    out.off = localStorage.getItem(VISIT_OFF_KEY) === "1";
    if (out.off) { localStorage.removeItem(VISIT_KEY); return out; }
    const now = Date.now(), rec = JSON.parse(localStorage.getItem(VISIT_KEY) || "null");
    // First visit: nothing is new. A visit started more than 30 minutes after the last activity, or more
    // than an hour after the previous one began (a record without its start is from before this rule:
    // treated as over): what came after that last activity is new. Otherwise the same visit goes on, with
    // the same mark.
    out.started = !!(rec && rec.last && (now - rec.last > VISIT_GAP_MS || !rec.start || now - rec.start > VISIT_MAX_MS));
    if (rec && rec.last) out.prev = out.started ? rec.last : rec.prev || null;
    out.start = out.started || !rec || !rec.start ? now : rec.start;
    localStorage.setItem(VISIT_KEY, JSON.stringify({ prev: out.prev, last: now, start: out.start }));
    out.touched = now;
  } catch (e) { /* storage blocked: no marks */ }
  return out;
})();
// Back on a page left open (a tab, or the app on the home screen) after more than 30 minutes away, or an
// hour after the visit began: a new visit starts, as if the page had been reloaded. What came while the
// reader was away is new; what they had already seen loses its mark. Returns true when the marks changed.
function resumeVisit() {
  const now = Date.now();
  if (VISIT.off || !VISIT.touched || (now - VISIT.touched <= VISIT_GAP_MS && now - VISIT.start <= VISIT_MAX_MS)) return false;
  VISIT.prev = VISIT.touched;
  VISIT.start = now;
  VISIT.started = true;
  VISIT.touched = 0;  // so touchVisit writes the new visit at once
  touchVisit();
  return true;
}
// Activity keeps the visit open, written at most once a minute.
function touchVisit() {
  if (VISIT.off || Date.now() - VISIT.touched < 60e3) return;
  VISIT.touched = Date.now();
  try { localStorage.setItem(VISIT_KEY, JSON.stringify({ prev: VISIT.prev, last: VISIT.touched, start: VISIT.start })); } catch (e) { /* blocked */ }
}
const isNewItem = (i) => VISIT.prev !== null && Date.parse(i.first_seen || i.published) > VISIT.prev;
// A story is "new" when its first article came after the previous visit, "updated" (+n) when it was known
// then and n articles were added since. Its first article is looked up in all the data, not only the
// period shown, so a known incident with a fresh article in the 7-day view still reads as updated.
let firstSeenOf = null, firstSeenFor = null;
function storyFirstSeen(c) {
  if (firstSeenFor !== ITEMS) {
    firstSeenFor = ITEMS; firstSeenOf = new Map();
    for (const i of ITEMS) {
      const t = Date.parse(i.first_seen || i.published);
      if (!(firstSeenOf.get(i.cluster) <= t)) firstSeenOf.set(i.cluster, t);
    }
  }
  return Math.min(...[...new Set(c.items.map((i) => i.cluster))].map((k) => firstSeenOf.get(k) ?? Infinity));
}
function storyStatus(c) {
  if (VISIT.prev === null) return null;
  const added = c.items.filter(isNewItem).length;
  if (!added) return null;
  return storyFirstSeen(c) > VISIT.prev ? { kind: "new" } : { kind: "updated", added };
}
const BASE_TITLE = document.title;
let hiddenArrivals = 0;  // incidents arrived while the tab was in the background: shown in its title

const FEED_SEEN = new Set();  // feed lines already shown: only new lines fade in

const $ = (id) => document.getElementById(id);

// iOS Safari shows :active (the press feedback) only on pages that listen to touches.
document.addEventListener("touchstart", () => {}, { passive: true });

function el(tag, attrs, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") node.className = v;
    else if (k === "text") node.textContent = v;
    else node.setAttribute(k, v);
  }
  for (const child of children) if (child != null) node.append(child);
  return node;
}

function svg(tag, attrs) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if ((k === "fill" || k === "stroke") && String(v).startsWith("var(")) node.style.setProperty(k, v);
    else node.setAttribute(k, v);
  }
  return node;
}

function safeHref(url) {
  return /^https?:\/\//i.test(url || "") ? url : null;
}

function link(url, text) {
  const href = safeHref(url);
  return href ? el("a", { href, rel: "noopener noreferrer", text }) : el("span", { text });
}

// Under a day, in minutes or hours; beyond, in calendar days, like the day headings of the incident log
// (an article of Thursday 22:00 read on Saturday 08:00 is "2 days ago", not "yesterday").
function ago(iso, now = Date.now()) {
  const t = Date.parse(iso), s = Math.max(0, (now - t) / 1000);
  if (s < 3600) return `${Math.max(1, Math.round(s / 60))} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  const midnight = (x) => { const d = new Date(x); return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime(); };
  const d = Math.max(1, Math.round((midnight(now) - midnight(t)) / 86400e3));
  return d === 1 ? "yesterday" : `${d} days ago`;
}

// The collection schedule: the clock Worker (swiss-cyber-watch-cron) starts a run at minutes 17 and 47 of
// every hour ("17,47 * * * *"), and its data is on the site about 3 minutes later (Workers KV). If that
// cron changes, change these too.
const RUN_EVERY_MIN = 30, RUN_MINUTE = 17, PUBLISH_MIN = 3;
// No run for this long: the status shows "stale" (four runs missed in a row).
const STALE_MS = 3 * 3600e3;
const OPERATIONAL_SHARE = 0.9;

// When the next collection should be on the site: the first scheduled run after the last one, plus the
// publishing time. Null once that time is well past (a run was skipped or failed): then the page announces
// nothing, and the stale status takes over if it lasts.
function nextUpdate(generatedIso, now = Date.now()) {
  const gen = Date.parse(generatedIso), step = RUN_EVERY_MIN * 60e3, offset = RUN_MINUTE * 60e3;
  let slot = Math.floor((gen - offset) / step) * step + offset;
  while (slot <= gen) slot += step;
  const due = slot + PUBLISH_MIN * 60e3;
  if (now - due > 10 * 60e3) return null;
  return due;
}

function updatedLabel(iso, now = Date.now()) {
  // Exact under a day ("1 h 34 min ago"): a rounded "2 h ago" next to "next in 27 min" reads as a missed run.
  const min = Math.max(0, Math.floor((now - Date.parse(iso)) / 60e3));
  if (min < 1) return "just now";
  if (min < 60) return `${min} min ago`;
  if (min < 1440) return `${Math.floor(min / 60)} h ${String(min % 60).padStart(2, "0")} min ago`;
  return ago(iso);
}

function nextLabel(due, now = Date.now()) {
  if (due === null) return "";
  const min = Math.ceil((due - now) / 60e3);
  if (min <= 0) return " · next: any minute";
  if (min < 60) return ` · next in ${min} min`;
  return ` · next in ${Math.floor(min / 60)} h ${String(min % 60).padStart(2, "0")}`;
}

// A day ("2026-12-19") is a calendar date, shown as written; a time is shown in the reader's time zone.
function shortDate(iso) {
  const day = /^\d{4}-\d{2}-\d{2}$/.test(iso);
  return new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", ...(day ? { timeZone: "UTC" } : {}) });
}

// A calendar day ("2026-12-14") as its weekday and day of the month: "Mon 14".
function weekdayDate(day) {
  return new Date(day).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", timeZone: "UTC" });
}

// The reader's calendar day of a time, as "2026-12-19": the stories' charts count by it, like the day
// headings of the incident log (in UTC, an article of 00:30 in Zurich fell on the day before).
function localDay(t) {
  const d = new Date(t);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}
// The calendar days from the one of `from` to the one of `to`, oldest first (a day is 23 or 25 h when the clocks change).
function localDays(from, to) {
  const out = [], d = new Date(from), last = localDay(to);
  for (let c = new Date(d.getFullYear(), d.getMonth(), d.getDate()); localDay(c) <= last; c.setDate(c.getDate() + 1)) out.push(localDay(c));
  return out;
}

function countUp(node, value) {
  // From the value shown to the new one (12 -> 25, not 0 -> 25); a newer call takes over a running one.
  const from = Number(node.dataset.v) || 0;
  node.dataset.v = String(value);
  const run = (node._run = (node._run || 0) + 1);
  if (REDUCED || !Number.isFinite(value) || value === from) { node.textContent = String(value); return; }
  const start = performance.now(), dur = RENDERED ? 350 : 700;
  const step = (t) => {
    if (node._run !== run) return;
    const p = Math.min(1, (t - start) / dur);
    node.textContent = String(Math.round(from + (value - from) * (1 - Math.pow(1 - p, 3))));
    if (p < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

async function getJSON(path, fallback) {
  try {
    const res = await fetch(path, { cache: "no-cache" });
    if (!res.ok) throw new Error(res.status);
    return await res.json();
  } catch (e) {
    return fallback;
  }
}

/* ---------------------------------------------------------------- data */

// Collection started on this date; before it, feeds only gave their latest items.
function coverageStart() {
  const t = Date.parse(STATS.collection_start || "");
  return Number.isFinite(t) ? t : null;
}

function partialPeriod() {
  const start = coverageStart();
  return start !== null && start > Date.now() - state.days * 86400e3;
}

// Periods are counted from the time the data was collected, like the figures the collector computes.
const dataTime = () => Date.parse((STATS.periods || {}).generated || META.generated || "") || Date.now();
// The figures of the selected period, counted once by the collector (stats.json, periods).
const figures = () => (STATS.periods || {})[String(state.days)] || null;
// Swiss-related stories of a period, by cluster id: what the collector's figures refer to.
const swissStories = (period) => new Map(clusters(period.filter((i) => i.swiss)).map((c) => [c.items[0].cluster, c]));

function inPeriod(items) {
  const since = dataTime() - state.days * 86400e3;
  return items.filter((i) => Date.parse(i.published) >= since);
}

// Headline shown for a story: French, then English, then German, then Italian; the newest within a language.
const LANG_RANK = { fr: 0, en: 1, de: 2, it: 3 };

function clusters(items) {
  const map = new Map();
  for (const item of items) {
    if (!map.has(item.cluster)) map.set(item.cluster, []);
    map.get(item.cluster).push(item);
  }
  return [...map.values()].map((list) => {
    list.sort((a, b) => b.published.localeCompare(a.published));
    // An incident report first (a story with one is an incident), then French, English, German, then
    // the newest: same rule as lead_item() in collector/outputs.py.
    const lead = [...list].sort((a, b) =>
      (a.category !== "incident") - (b.category !== "incident")
      || (LANG_RANK[a.lang] ?? 3) - (LANG_RANK[b.lang] ?? 3) || b.published.localeCompare(a.published))[0];
    // latest = the headline to display; newest = the most recent article, for ordering and dates.
    return { items: list, latest: lead, newest: list[0], sources: new Set(list.map((i) => i.source_name)) };
  });
}

/* ---------------------------------------------------------------- map */

// Rough outline of Switzerland (lon, lat), enough for a dot-matrix map.
let CH_OUTLINE = [];

// Places on the map (name, position). Which stories are in which place is decided by the collector; organisations count at their
// head office (Bedag -> Bern, Abacus -> St. Gallen...), which the page says in its legend.
let PLACES = [], BASE_PLACES = [];

const fold = (t) => t.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
function setPlaces(data) {
  CH_OUTLINE = (data && data.outline) || [];
  BASE_PLACES = ((data && data.places) || []).map((p) => [p.name, p.lon, p.lat]);
  addExtraPlaces();
}
// Plus the municipalities that only the AI model's answers name (collector: stats.extra_places).
function addExtraPlaces() {
  const known = new Set(BASE_PLACES.map((p) => p[0]));
  PLACES = BASE_PLACES.concat(((STATS && STATS.extra_places) || [])
    .filter((p) => p && !known.has(p.name)).map((p) => [p.name, p.lon, p.lat]));
}

// The places a story is in: those its articles name. The collector matches them (one matcher, in
// collector/places.py) and stores them on each item; the page never matches titles itself.
const storyPlaces = (c) => new Set(c.items.flatMap((i) => i.places || []));

// The map: incident stories only, by place, with the organisations hit there (newest first).
function incidentPlaces(period) {
  const inc = incidentSet(), counts = new Map(), F = figures();
  for (const c of clusters(period.filter((i) => inc.has(i.cluster)))) {
    const org = [c.latest, ...c.items].map((i) => i.ai_target).find(Boolean);  // as in the incident log
    for (const name of storyPlaces(c)) {
      const row = counts.get(name) || { stories: 0, incidents: 0, last: null, orgs: [], started: 0 };
      row.stories++; row.incidents++;
      // When its latest incident began (first article), not when it was last covered: the map says where
      // and when it hit; a late repeat by another outlet must not look like a new attack (21.12.2026, Rolex).
      const begun = Date.parse((F && F.incident_started && F.incident_started[c.items[0].cluster])
        || c.items.reduce((a, i) => (i.published < a ? i.published : a), c.items[0].published));
      if (begun > row.started) row.started = begun;
      if (!row.started) row.started = Date.parse(c.newest.published);
      row.orgs.push({ org, at: c.newest.published });
      if (!row.last || c.newest.published > row.last.newest.published) { row.last = c; row.lastBegun = begun; }
      counts.set(name, row);
    }
  }
  for (const row of counts.values()) {
    row.newest = Date.parse(row.last.newest.published);
    row.fresh = Date.now() - row.started < 86400e3;            // a new incident: pings, "new · 24 h"
    row.again = !row.fresh && Date.now() - row.newest < 86400e3;  // an older one covered again today
    row.orgs = [...new Set(row.orgs.sort((a, b) => b.at.localeCompare(a.at)).map((o) => o.org).filter(Boolean))];
  }
  return counts;
}

const placeSlug = (name) => fold(name).replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");

function clusterInPlace(c, name) {
  return storyPlaces(c).has(name);
}

// Click on a city (map or list): show its stories in the feed. Shareable as #place-<name>.
// A day picked on the web attacks chart: the feed shows stories from the day before to the day after.
function nearDay(published, day) {
  const t = Date.parse(published), d = Date.parse(day);
  return t >= d - 86400e3 && t < d + 2 * 86400e3;
}

function selectDay(day) {
  state.day = day || null;
  state.shown = PAGE;
  renderFeed(inPeriod(ITEMS));
  if (state.day) $("h-feed").scrollIntoView({ behavior: REDUCED ? "auto" : "smooth", block: "start" });
}

function selectPlace(name, scroll = true) {
  state.place = name || null;
  state.shown = PAGE;
  try {
    history.replaceState(null, "", state.place ? `#place-${placeSlug(state.place)}` : location.pathname);
  } catch (e) { /* sandboxed frames */ }
  // Update highlights in place: re-drawing the map would replay its entrance animation.
  document.querySelectorAll("[data-place]").forEach((n) => {
    const on = n.dataset.place === state.place;
    n.classList.toggle("active", on);
    if (n.tagName === "BUTTON") n.setAttribute("aria-pressed", String(on));
  });
  // The incident log beside the map shows that place's incidents; the feed below, all its stories.
  renderIncidents(inPeriod(ITEMS));
  renderFeed(inPeriod(ITEMS));
  if (scroll && state.place) $("h-incidents").closest("section").scrollIntoView({ behavior: REDUCED ? "auto" : "smooth", block: "nearest" });
}

function placeFromHash() {
  const m = /^#place-([a-z0-9-]+)$/.exec(location.hash || "");
  if (!m) return null;
  const hit = PLACES.find(([name]) => placeSlug(name) === m[1]);
  return hit ? hit[0] : null;
}

/* Link to one incident: #incident-<organisation>-<id>. The id is the start of one of its articles' ids,
   so a link keeps working when the story gains articles or is regrouped; the name is only for reading. */
const TARGET_MS = 3200;
const idSlug = (text) => String(text || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase()
  .replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 40).replace(/-+$/, "");
const storyOrg = (c) => [c.latest, ...c.items].map((i) => i.ai_target).find(Boolean);

function incidentHash(c) {
  const org = idSlug(storyOrg(c));
  return `#incident-${org ? org + "-" : ""}${c.items[0].id.slice(0, 8)}`;
}

function incidentFromHash() {
  const m = /^#incident-(?:[a-z0-9-]*-)?([0-9a-f]{8})$/.exec(location.hash || "");
  return m ? m[1] : null;
}

// A short message at the bottom of the screen, in the console's style; gone after a few seconds.
function toast(text) {
  document.querySelectorAll(".toast").forEach((t) => t.remove());
  const t = el("div", { class: "toast", role: "status" }, el("span", { class: "p", text: ">" }), " ", text);
  document.body.append(t);
  setTimeout(() => t.classList.add("out"), 4200);
  setTimeout(() => t.remove(), 4800);
}

// Opened from a link: the incident's period is chosen, the list opened at it, the story opened and
// locked on (style.css, .inc-row.target), and its places answer on the map.
function focusIncident(id8, scroll = true) {
  const item = ITEMS.find((i) => i.id.startsWith(id8));
  if (!item) { toast("this incident is no longer on the site: articles are kept 120 days"); return; }
  const newest = Math.max(...ITEMS.filter((i) => i.cluster === item.cluster).map((i) => Date.parse(i.published)));
  const age = (dataTime() - newest) / 86400e3;
  if (age > state.days) {
    const days = [7, 30, 90].find((d) => d >= age);
    if (!days) { toast("this incident is older than 90 days, the longest period shown"); return; }
    state.days = days;
  }
  state.place = null;
  state.target = id8;
  state.targetAt = Date.now();
  render();
  let row = document.querySelector(`.inc-row[data-ids~="${id8}"]`);
  if (!row) { state.incOpen = true; renderIncidents(inPeriod(ITEMS)); row = document.querySelector(`.inc-row[data-ids~="${id8}"]`); }
  if (!row) { toast("this story is not listed as a Swiss incident any more"); state.target = null; return; }
  // A short story is centred; a long one (many articles) starts at its title, below the top bar.
  if (scroll) row.scrollIntoView({ behavior: REDUCED ? "auto" : "smooth", block: row.offsetHeight > innerHeight * 0.55 ? "start" : "center" });
  // Its places answer on the map with the same ripple as a new incident.
  const places = new Set(ITEMS.filter((i) => i.cluster === item.cluster).flatMap((i) => i.places || []));
  document.querySelectorAll(".map .city-g").forEach((g) => {
    if (!places.has(g.dataset.place)) return;
    const dot = g.querySelector("circle.city");
    const ring = svg("circle", { cx: dot.getAttribute("cx"), cy: dot.getAttribute("cy"), r: Number(dot.getAttribute("r")) + 2, class: "arrive" });
    g.append(ring);
    setTimeout(() => ring.remove(), 4600);
  });
}

// Shares the link: the phone's share sheet where there is one, else the clipboard. The address bar
// shows the link too, so it can always be copied from there.
async function shareIncident(c, button) {
  const url = location.origin + location.pathname + incidentHash(c);
  try { history.replaceState(null, "", incidentHash(c)); } catch (e) { /* sandboxed frames */ }
  const org = storyOrg(c);
  if (navigator.share && matchMedia("(pointer: coarse)").matches) {
    try { await navigator.share({ title: org ? `${org}: ${c.latest.title}` : c.latest.title, url }); } catch (e) { /* closed */ }
    return;
  }
  try {
    await navigator.clipboard.writeText(url);
    button.classList.remove("done"); void button.offsetWidth; button.classList.add("done");
    button.querySelector(".share-t").textContent = "link copied";
    clearTimeout(button._t);
    button._t = setTimeout(() => { button.classList.remove("done"); button.querySelector(".share-t").textContent = "copy link"; }, 2200);
  } catch (e) {
    toast("copy the link from the address bar");
  }
}

function shareButton(c) {
  const icon = svg("svg", { viewBox: "0 0 24 24", class: "share-ic", "aria-hidden": "true" });
  icon.append(svg("path", { class: "chain", d: "M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71" }),
              svg("path", { class: "chain", d: "M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71" }),
              svg("path", { class: "check", d: "M5 12.5l4.5 4.5L19 7.5" }));
  const b = el("button", { type: "button", class: "share", title: "Link to this incident, with all its sources" },
    icon, el("span", { class: "share-t", text: "copy link" }));
  b.addEventListener("click", (e) => { e.preventDefault(); shareIncident(c, b); });
  return b;
}

function inside(x, y, poly) {
  let hit = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i], [xj, yj] = poly[j];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) hit = !hit;
  }
  return hit;
}

let MAP_DOTS = null;
function mapDots() {
  if (MAP_DOTS) return MAP_DOTS;
  const k = Math.cos((46.8 * Math.PI) / 180), step = 0.05;
  const poly = CH_OUTLINE.map(([lon, lat]) => [lon * k, lat]);
  const dots = [];
  for (let lat = 47.84; lat >= 45.78; lat -= step) {
    for (let x = 5.9 * k; x <= 10.55 * k; x += step) {
      if (inside(x, lat, poly)) dots.push([x, lat]);
    }
  }
  MAP_DOTS = { dots, k };
  return MAP_DOTS;
}

// Map labels, for every place at once: the most covered first, each in the first free spot (right,
// left, above, below its point), never over another point or label and always inside the map. A label
// with no free spot is left out: the name stays in the hover card, the list under the map and for
// screen readers. Sizes are in map units (the font is 15 px monospace, about 9.1 units a character).
// font: the labels' size in map units (15 on a wide map, more on a phone, so a name stays about 11 px on
// screen); boxes and offsets scale with it. A larger font leaves room for fewer names: the most recent first.
function placeLabels(entries, W, H, font = 15) {
  // A margin from the map's sides: on a phone the map runs to the screen's edges, and a name ending on
  // them was cut (21.12.2026: "usanne"). Widths a little generous for the same reason (the outline).
  const f = font / 15, CHAR = 9.4 * f, M = 8 * f, placed = [];
  const points = entries.map((e) => ({ x0: e.cx - e.size - 2, y0: e.cy - e.size - 2, x1: e.cx + e.size + 2, y1: e.cy + e.size + 2 }));
  const free = (b) => b.x0 >= M && b.y0 >= 0 && b.x1 <= W - M && b.y1 <= H
    && ![...points, ...placed].some((o) => b.x0 < o.x1 && b.x1 > o.x0 && b.y0 < o.y1 && b.y1 > o.y0);
  // Recent places first (by the day of their latest incident), then the busiest: on a full map, yesterday's
  // incident keeps its name rather than a place with more, older ones.
  const daysAgo = (e) => Math.floor((Date.now() - e.newest) / 86400e3);
  for (const e of [...entries].sort((a, b) => daysAgo(a) - daysAgo(b) || b.stories - a.stories || a.name.localeCompare(b.name))) {
    const w = e.name.length * CHAR, d = e.size + 4, { cx, cy } = e;
    const spots = [
      { x: cx + d, y: cy + 5 * f, anchor: "start", box: { x0: cx + d, y0: cy - 10 * f, x1: cx + d + w, y1: cy + 7 * f } },
      { x: cx - d, y: cy + 5 * f, anchor: "end", box: { x0: cx - d - w, y0: cy - 10 * f, x1: cx - d, y1: cy + 7 * f } },
      { x: cx, y: cy - d - 1, anchor: "middle", box: { x0: cx - w / 2, y0: cy - d - 14.5 * f, x1: cx + w / 2, y1: cy - d + 1 } },
      { x: cx, y: cy + d + 12 * f, anchor: "middle", box: { x0: cx - w / 2, y0: cy + d - 2, x1: cx + w / 2, y1: cy + d + 13 * f } },
    ];
    const spot = spots.find((s) => free(s.box));
    if (!spot) continue;
    placed.push(spot.box);
    const label = svg("text", { x: spot.x.toFixed(1), y: spot.y.toFixed(1), "text-anchor": spot.anchor });
    label.textContent = e.name;
    e.g.append(label);
  }
}

let mapSwept = false, mapSweep = null;
// A conic mask whose angle can be animated (@property): the grid's reveal under the radar needle.
const MASK_TURNS = !!(window.CSS && CSS.supports && CSS.registerProperty
  && (CSS.supports("mask-image", "conic-gradient(#000, #000)") || CSS.supports("-webkit-mask-image", "conic-gradient(#000, #000)")));
// A period picked by the reader replays the sweep once more, if the map is on screen (bind(), the periods).
let sweepTimers = [];
// The grid is drawn once per page and kept: a period switch only redraws the places and relights the grid
// (21.12.2026: replaying the sweep on a switch made the places vanish and pop back).
let GRID = null;
let MAP_SCAN = false;  // set by a period switch (bind): the next map drawing sends one scan ring
// The grid as one picture, for the sweep: a canvas with the same dots. A mask turning over the grid's 1,300
// circles made the browser recompute the style of every circle on every frame (a custom property changing on
// their parent: 25 ms a frame on a mid-range PC, measured 21.12.2026), and repaint them all: jerky on Edge,
// above all while scrolling. One canvas has no children: the mask turns over a single picture.
function gridCanvas(base, color) {
  const w = base.clientWidth, h = base.clientHeight, dpr = Math.min(2, window.devicePixelRatio || 1);
  if (!w || !h) return null;
  const cv = document.createElement("canvas");
  cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr);
  cv.setAttribute("aria-hidden", "true");
  const ctx = cv.getContext("2d");
  if (!ctx) return null;
  const vb = base.viewBox.baseVal, k = Math.min(cv.width / vb.width, cv.height / vb.height);
  const ox = (cv.width - vb.width * k) / 2, oy = (cv.height - vb.height * k) / 2;
  ctx.fillStyle = color;
  ctx.beginPath();
  for (const c of base.querySelectorAll("circle")) {
    const x = ox + c.cx.baseVal.value * k, y = oy + c.cy.baseVal.value * k, r = c.r.baseVal.value * k;
    ctx.moveTo(x + r, y);
    ctx.arc(x, y, r, 0, 2 * Math.PI);
  }
  ctx.fill();
  return cv;
}

function runSweep(box, turn, reveal = false) {
  sweepTimers.forEach(clearTimeout);
  // First time: the grid is revealed under the needle by one rotating mask (style.css, .reveal), not 1,300
  // dot animations. Where masks cannot turn (older browsers), it fades in during the turn instead.
  box.classList.toggle("reveal", reveal);
  box.style.setProperty("--turn", `${turn}ms`);
  // The mask turns over a picture of the grid (gridCanvas), the grid itself hidden until the turn is done.
  // The afterglow: a bright copy of it, seen only in a band just behind the needle, so the dots light up as
  // it passes and fade back, as on a radar screen. One more mask, gone after the turn (style.css).
  box.querySelectorAll(".map-cv, .map-glow").forEach((n) => n.remove());
  const base = box.querySelector(".map-grid");
  let masked = false;
  if (reveal && MASK_TURNS && base) {
    const css = getComputedStyle(box);
    // The palette's own colours (style.css); without them, the grid fades in instead (no picture).
    const px = css.getPropertyValue("--map-px").trim(), blue = css.getPropertyValue("--blue").trim();
    const cv = px && blue ? gridCanvas(base, px) : null;
    const glow = cv && gridCanvas(base, blue);
    if (cv && glow) {
      cv.className = "map-cv";
      glow.className = "map-glow";
      base.after(cv, glow);
      masked = true;
    }
  }
  box.classList.toggle("masked", masked);
  box.classList.remove("sweep-wait");
  box.classList.add("sweeping");
  // The ending: as the needle completes its turn, the grid takes the picture's place with the heat around
  // the places already drawn, and the plain picture fades out over it (style.css, .map-cv.out): the heat
  // warms up with one fading picture, not 600 dots changing colour frame by frame. Then the needle, rings
  // and echoes leave.
  sweepTimers = [setTimeout(() => {
      if (!masked) return;
      box.classList.remove("reveal", "masked");
      box.querySelectorAll(".map-cv").forEach((n) => n.classList.add("out"));
    }, turn),
    setTimeout(() => {
      box.classList.remove("sweeping", "reveal", "masked");
      box.querySelectorAll(".map-cv, .map-glow").forEach((n) => n.remove());
      box.querySelectorAll(".sweep, .blip").forEach((n) => n.remove());
    }, turn + 1000)];
}
function onScreen(node) {
  const r = node.getBoundingClientRect();
  return r.bottom > 0 && r.top < (window.innerHeight || document.documentElement.clientHeight);
}

// The incident log and the map answer each other on hover (a mouse only; on touch, a tap filters): an
// incident lights its places, a place lights its incidents.
function hotPlaces(names) {
  let any = false;
  document.querySelectorAll(".map .city-g").forEach((g) => {
    const hot = !!names && names.includes(g.dataset.place);
    g.classList.toggle("hot", hot);
    any = any || hot;
  });
  // The other places step back, as the other days do on a chart (style.css, .map .hovering).
  const map = $("map");
  if (map) map.classList.toggle("hovering", any);
}
function hotRows(name) {
  document.querySelectorAll(".inc-row").forEach((r) => r.classList.toggle("hot", !!name && (r.dataset.places || "").split("|").includes(name)));
}
document.addEventListener("pointerover", (e) => {
  if (e.pointerType === "touch") return;
  const row = e.target.closest && e.target.closest(".inc-row");
  if (row === hotPlaces.row) return;
  hotPlaces.row = row;
  hotPlaces(row && row.dataset.places ? row.dataset.places.split("|") : null);
});

function renderMap(period) {
  const box = $("map");
  const { dots, k } = mapDots();
  const W = 640, H = 400, x0 = 5.9 * k, x1 = 10.55 * k, y0 = 47.86, y1 = 45.76;
  const sx = (x) => ((x - x0) / (x1 - x0)) * W;
  const sy = (y) => ((y0 - y) / (y0 - y1)) * H;
  const r = Math.min(W / ((x1 - x0) / 0.05), H / ((y0 - y1) / 0.05)) * 0.36;
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "map-main" });
  // The grid, in a layer of its own under the places: revealed by one mask on the first sweep (style.css).
  const firstGrid = !GRID;
  if (firstGrid) {
    const layer = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "map-grid", "aria-hidden": "true" });
    GRID = { layer, cells: dots.map(([x, y]) => {
      const c = svg("circle", { cx: sx(x).toFixed(1), cy: sy(y).toFixed(1), r: r.toFixed(2), class: "px" });
      layer.append(c);
      return { c, x: sx(x), y: sy(y) };
    }) };
  }
  const gridLayer = GRID.layer, grid = GRID.cells;
  // A period switch: a copy of the grid as it was, faded out over the new glow (style.css, .map-grid-old).
  const oldGlow = MAP_SCAN && !REDUCED && mapSwept && !firstGrid ? gridLayer.cloneNode(true) : null;
  if (oldGlow) {
    oldGlow.setAttribute("class", "map-grid-old");
    oldGlow.addEventListener("animationend", () => oldGlow.remove());
  }
  for (const d of grid) if (d.c.classList.contains("lit")) { d.c.classList.remove("lit"); d.c.style.removeProperty("--lit"); }
  // The sonar pings, over the map in a layer of their own (style.css, .map-fx).
  const fx = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "map-fx", "aria-hidden": "true" });
  // The radar sweep's centre (below) and the time its needle takes for one turn.
  const SX = W / 2, SY = H / 2, TURN = 1300;
  // A period switch: one ring from the centre, as a new scan (style.css, .scan); removed when done.
  const scanning = MAP_SCAN && !REDUCED && mapSwept;
  if (scanning) {
    const ring = svg("circle", { cx: SX, cy: SY, r: Math.hypot(W, H) / 2, class: "scan" });
    ring.addEventListener("animationend", () => ring.remove());
    fx.append(ring);
  }
  MAP_SCAN = false;
  // Once per visit, never on a period switch.
  const sweep = !mapSwept && !REDUCED && "IntersectionObserver" in window;
  if (!sweep && firstGrid) gridLayer.classList.add("grid-in");
  const hit = [];  // the places drawn: where the grid lights up
  // Once per visit, when the map first comes into view: a radar needle turns once around the middle of the
  // country, as in the logo, and the grid appears behind it. Not on a phone scrolled past, not twice, not
  // with reduced motion. The same dots and animation as before, plus one turning shape: no cost.
  if (sweep) {
    box.classList.add("sweep-wait");
    // The needle and its fading trail: a 50° wedge, bright at its leading edge (style.css, .sweep).
    const R = Math.hypot(W, H) / 2 + 10, wedge = (deg) => {
      const a = (deg * Math.PI) / 180;
      return `M${SX},${SY} L${SX},${SY - R} A${R},${R} 0 0 0 ${(SX - R * Math.sin(a)).toFixed(1)},${(SY - R * Math.cos(a)).toFixed(1)} Z`;
    };
    const g = svg("g", { class: "sweep" });
    g.append(svg("path", { d: wedge(50), class: "sweep-trail" }), svg("path", { d: wedge(12), class: "sweep-trail" }),
      svg("line", { x1: SX, y1: SY, x2: SX, y2: SY - R, class: "sweep-needle" }));
    // Range rings around the centre, as on the logo: shown with the needle, gone with it.
    const rings = svg("g", { class: "sweep sweep-rings" });
    for (const k of [0.3, 0.6, 0.9]) rings.append(svg("circle", { cx: SX, cy: SY, r: (R * k).toFixed(1) }));
    root.append(rings, g);
    if (!mapSweep) {
      mapSweep = new IntersectionObserver((entries) => {
        if (!entries.some((e) => e.isIntersecting)) return;
        mapSweep.disconnect();
        mapSwept = true;
        runSweep(box, TURN, true);
      }, { threshold: 0.35 });
      mapSweep.observe(box);
    }
  }

  const counts = incidentPlaces(period);
  let pings = 0;
  const card = el("div", { class: "map-card", role: "status", "aria-live": "polite" });
  card.hidden = true;
  const showCard = (name, row, cx, cy, touch) => {
    const lead = row.last.latest;
    card.replaceChildren(
      el("div", { class: "mc-head" }, el("b", { text: name }),
        row.fresh ? el("span", { class: "mc-new", text: "new · 24 h" })
          : row.again ? el("span", { class: "mc-again", text: "covered again · 24 h" }) : null),
      el("div", { class: "mc-counts" },
        el("span", { class: "crit", text: `${row.incidents} incident${row.incidents === 1 ? "" : "s"}` })),
      row.orgs.length ? el("div", { class: "mc-orgs", text: row.orgs.slice(0, 4).join(" · ") + (row.orgs.length > 4 ? ` · +${row.orgs.length - 4}` : "") }) : null,
      el("div", { class: "mc-title", text: lead.title }),
      el("div", { class: "mc-meta", text: `${lead.source_name} · ${ago(row.last.newest.published)}`
        + (row.lastBegun && dayKey(row.lastBegun) !== dayKey(row.newest) ? ` · first reported ${new Date(row.lastBegun).toLocaleDateString("en-GB", { day: "numeric", month: "short" })}` : "") }),
      el("div", { class: "mc-hint", text: touch ? "tap again to see its stories" : "click to see its stories" }));
    card.dataset.for = name;
    card.hidden = false;
    // Next to the point, flipped and clamped so the card stays inside the map on any width.
    const bw = box.clientWidth, bh = box.clientHeight, cw = card.offsetWidth, ch = card.offsetHeight, gap = 14;
    const px = (cx / W) * bw, py = (cy / H) * bh;
    let left = px + gap, top = py + gap;
    if (left + cw > bw) left = px - gap - cw;
    if (top + ch > bh) top = py - gap - ch;
    card.style.left = `${Math.max(0, Math.min(left, bw - cw))}px`;
    card.style.top = `${Math.max(0, Math.min(top, bh - ch))}px`;
  };
  const hideCard = () => { card.hidden = true; delete card.dataset.for; };
  const list = $("places");
  list.replaceChildren();
  const ranked = [...counts.entries()].sort((a, b) => b[1].stories - a[1].stories);
  const labels = [];
  for (const [name, lon, lat] of PLACES) {
    const row = counts.get(name);
    if (!row) continue;
    const cx = sx(lon * k), cy = sy(lat);
    const g = svg("g", { class: "city-g" + (state.place === name ? " active" : ""), role: "button", tabindex: "0",
      "aria-label": `${name}: show its stories`, "data-place": name });
    // Swept: the place and its name appear as the needle reaches them, not before (style.css, .sweeping .city-g).
    if (sweep) g.style.setProperty("--at", `${Math.round((((Math.atan2(cx - SX, SY - cy) / (2 * Math.PI)) + 1) % 1) * TURN)}ms`);
    // Touch has no hover: the first tap shows the card, a second tap on the same place filters.
    let pointer = "mouse";
    g.addEventListener("pointerdown", (e) => { pointer = e.pointerType; });
    g.addEventListener("click", () => {
      if (pointer === "touch" && card.dataset.for !== name) { showCard(name, row, cx, cy, true); return; }
      hideCard();
      selectPlace(state.place === name ? null : name);
    });
    g.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); selectPlace(state.place === name ? null : name); } });
    g.addEventListener("pointerenter", (e) => { if (e.pointerType !== "touch") { showCard(name, row, cx, cy, false); hotRows(name); } });
    g.addEventListener("pointerleave", (e) => { if (e.pointerType !== "touch") { hideCard(); hotRows(null); } });
    // Keyboard focus only: a tap also focuses the place, and must not count as the first tap.
    g.addEventListener("focus", () => { if (g.matches(":focus-visible")) showCard(name, row, cx, cy, false); });
    g.addEventListener("blur", hideCard);
    const size = 3 + Math.min(6, Math.sqrt(row.stories) * 2);
    // Fades with the age of its latest incident: full in the last 24 hours, down to 35 % after two weeks (or at
    // the start of a shorter period). Counted in days, not as a share of the period: with incidents only, a
    // share of 30 or 90 days left every point bright.
    const horizon = Math.min(state.days, 14);
    // The heat fades from the start of the place's latest incident, as its pings (incidentPlaces).
    const age = Math.max(0, (Date.now() - row.started) / 86400e3 - 1) / Math.max(1, horizon - 1);
    // Fades by colour, not transparency (style.css, .map .city-g): the grid would show through.
    const fade = 1 - 0.65 * Math.min(1, age);
    g.style.setProperty("--fade", `${Math.round(fade * 100)}%`);
    hit.push({ x: cx, y: cy, reach: 16 + size * 4, heat: ((fade - 0.35) / 0.65) ** 1.5 * 0.85 + 0.15 });
    // A new incident brought by a live update: one ripple, once.
    if (ARRIVED.has(name)) g.append(svg("circle", { cx, cy, r: size + 2, class: "arrive" }));
    // The radar's echo: when the needle passes a place hit, the place answers once (style.css, .blip).
    if (sweep) {
      const blip = svg("circle", { cx, cy, r: size + 2, class: "blip" });
      blip.style.animationDelay = `${Math.round((((Math.atan2(cx - SX, SY - cy) / (2 * Math.PI)) + 1) % 1) * TURN)}ms`;
      g.append(blip);
    }
    if (row.fresh) {
      const ping = svg("circle", { cx, cy, r: size + 2, class: "ping" + (row.incidents ? " inc" : "") });
      ping.style.animationDelay = `${(pings++ % 5) * 0.7}s`;
      fx.append(ping);
    }
    // A period switch: the place answers as the scan ring (radius 377 x .04 -> .53 in 1 s) reaches it.
    if (scanning) {
      const echo = svg("circle", { cx, cy, r: size + 2, class: "echo" });
      const t = Math.min(1, Math.max(0, (Math.hypot(cx - SX, cy - SY) / 377 - 0.04) / 0.49));
      echo.style.animationDelay = `${Math.round(t * 1000)}ms`;
      echo.addEventListener("animationend", () => echo.remove());
      fx.append(echo);
    }
    if (row.incidents) g.append(svg("circle", { cx, cy, r: size + 2, class: "ring" }));
    g.append(svg("circle", { cx, cy, r: size, class: "city" + (row.incidents ? " inc" : "") }));
    labels.push({ g, name, cx, cy, size, stories: row.stories, newest: row.newest });
    root.append(g);
  }
  // Names stay readable on a phone: about 11 px on screen whatever the map's width (15 map units on a wide one).
  const font = Math.min(26, Math.max(15, Math.round(11 / Math.max(0.1, (box.clientWidth || W) / W))));
  root.style.setProperty("--label", `${font}px`);
  placeLabels(labels, W, H, font);
  // The legend's far end: where a place's heat bottoms out (14 days, or the start of a shorter period).
  const end = $("heat-end");
  if (end) end.textContent = Math.min(state.days, 14) === 14 ? "2 weeks" : `${Math.min(state.days, 14)} days`;
  // The grid lights up around each place hit, like an LED panel: strongest at the place, fading with the
  // distance and with the age of its latest incident (style.css, .map .px.lit). Computed once per drawing.
  for (const d of grid) {
    let lit = 0;
    for (const p of hit) {
      const dist = Math.hypot(d.x - p.x, d.y - p.y);
      if (dist < p.reach) lit = Math.max(lit, (1 - dist / p.reach) ** 1.6 * p.heat);
    }
    if (lit > 0.03) { d.c.classList.add("lit"); d.c.style.setProperty("--lit", lit.toFixed(2)); }
  }
  ARRIVED.clear();
  for (const [name, row] of ranked.slice(0, 10)) {
    const btn = el("button", { type: "button", class: "place-btn" + (state.place === name ? " active" : ""), "aria-pressed": String(state.place === name), "data-place": name },
      el("span", { text: name }), el("b", { text: String(row.stories) }));
    if (row.orgs.length) btn.title = row.orgs.join(", ");
    btn.addEventListener("click", () => selectPlace(state.place === name ? null : name));
    list.append(el("li", { class: row.incidents ? "inc" : "" }, btn));
  }
  if (!ranked.length) list.append(el("li", {}, el("span", { text: "No place named yet" })));
  box.replaceChildren(...[gridLayer, oldGlow, root, fx, card].filter(Boolean));
  box.onkeydown = (e) => { if (e.key === "Escape") hideCard(); };
  box.onclick = (e) => { if (!e.target.closest(".city-g")) hideCard(); };
}

/* ---------------------------------------------------------------- ticker and sparklines */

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

/* ---------------------------------------------------------------- render */

// "yesterday 18:40", "18:40" today, "16 Dec" before.
function visitLabel(t) {
  const d = new Date(t), hm = d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  if (dayKey(t) === dayKey(Date.now())) return hm;
  if (dayKey(t) === dayKey(Date.now() - 86400e3)) return `yesterday ${hm}`;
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

// The incident log: one line per story, grouped by the day of its latest article (today, yesterday, a
// date), most recent first. A line opens to show every article of the story. Shown at first: every story
// of today, at least INC_MIN lines and at most INC_MAX (fewer on a phone); the rest behind a button that
// says how many of today's stories it hides. The red dot marks a story with an article in the last 24 h.
const NARROW = window.matchMedia("(max-width: 860px)").matches;
const INC_MIN = 5, INC_MAX = NARROW ? 6 : 9;

function dayKey(t) {
  const d = new Date(t);
  return `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;
}

function dayLabel(t, now = Date.now()) {
  if (dayKey(t) === dayKey(now)) return "today";
  if (dayKey(t) === dayKey(now - 86400e3)) return "yesterday";
  return new Date(t).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" });
}

// A new story lights up once, when it first appears; a redraw (period switch, fonts loaded, live update)
// continues the same animation instead of starting it again, and after it no longer glows.
// A reload in the same visit keeps the "new" tags but does not light them up again (like the opening
// animation, once per visit); a story that arrives while the page is open always lights up.
const GLOW_MS = 2600, GLOWED = new Map();
let GLOW_ON_LOAD = true, FIRST_RENDER_DONE = false;
try { GLOW_ON_LOAD = VISIT.started || sessionStorage.getItem("scw-booted") !== "1"; } catch (e) { /* storage blocked */ }
function glow(node, id) {
  if (!GLOWED.has(id) && !GLOW_ON_LOAD && !FIRST_RENDER_DONE) GLOWED.set(id, 0);
  const start = GLOWED.get(id) ?? (GLOWED.set(id, Date.now()), Date.now());
  const elapsed = Date.now() - start;
  if (elapsed >= GLOW_MS) return node;
  node.classList.add("glow");
  node.style.setProperty("--glow-delay", `${-elapsed}ms`);
  return node;
}

// An article about several incidents (a roundup, an overview, a live ticker), marked by the collector
// (collector/events.py, is_recap): said, so it does not read as one more attack.
function recapPill(item) {
  return item && item.recap
    ? el("span", { class: "recap-pill", title: "a recap: this article reports several incidents", text: "recap" })
    : null;
}

function statusPill(st) {
  if (!st) return null;
  return st.kind === "new"
    ? el("span", { class: "new-pill", title: "new since your previous visit", text: "new" })
    : el("span", { class: "new-pill upd-pill", title: `${st.added} new article${st.added > 1 ? "s" : ""} since your previous visit`, text: `+${st.added}` });
}

function incidentLine(c, started) {
  const ordered = [c.latest, ...c.items.filter((i) => i !== c.latest)];
  const places = [...new Set(c.items.flatMap((i) => i.places || []))];
  const s = c.sources.size, recent = Date.now() - Date.parse(c.newest.published) < 86400e3;
  // A follow-up of an incident first reported on an earlier day: said, so it does not read as a new attack.
  const since = started && dayKey(Date.parse(started)) !== dayKey(Date.parse(c.newest.published))
    ? new Date(started).toLocaleDateString("en-GB", { day: "numeric", month: "short" }) : null;
  // A place no article names, only where the organisation hit is based (collector: ai_seat), says so.
  const seat = places[0] && !c.items.some((i) => (i.places || []).includes(places[0]) && !i.place_seat);
  const where = places[0] && (seat ? `${places[0]} (head office)` : places[0]);
  const st = storyStatus(c), fresh = st && st.kind === "new";
  // Each piece kept whole: a narrow screen breaks the line between pieces, never inside one ("5 h" / "ago").
  // A known story's new articles are counted here, beside its sources, not before its title.
  const added = st && st.kind === "updated"
    ? el("span", { class: "seg added", title: `${st.added} new article${st.added > 1 ? "s" : ""} since your previous visit`, text: `+${st.added} new` }) : null;
  const rest = [];
  for (const piece of [where, s > 1 ? `${s} sources` : c.latest.source_name, added, ago(c.newest.published)]) {
    if (!piece) continue;
    if (rest.length) rest.push(" · ");
    rest.push(typeof piece === "string" ? el("span", { class: "seg", text: piece }) : piece);
  }
  // The organisation hit, as written in a headline of the story (collector: ai_target), in bold first:
  // who was hit, readable whatever the headline's language.
  const org = [c.latest, ...c.items].map((i) => i.ai_target).find(Boolean);
  const row = el("details", { class: "inc-row" + (recent ? " recent" : "") + (since ? " update" : "") + (fresh ? " fresh" : ""),
                              "data-ids": c.items.map((i) => i.id.slice(0, 8)).join(" "), "data-places": places.join("|") },
    el("summary", {},
      el("span", { class: "dot", "aria-hidden": "true" }),
      // The fact only (first reported on an earlier day), not a claim that the new article brings news.
      el("span", { class: "t" }, fresh ? statusPill(st) : null, since ? el("span", { class: "upd", text: `since ${since}` }) : null, recapPill(c.latest), link(c.latest.link, c.latest.title)),
      el("span", { class: "m" }, org ? el("strong", { class: "org", text: org }) : null, org ? " " : null, ...rest)));
  if (fresh) glow(row, c.items[0].cluster);
  const ul = el("ul");
  for (const item of ordered) {
    // Opened, the story shows which of its articles came since the previous visit.
    ul.append(el("li", st && isNewItem(item) ? { class: "new-art", title: "since your previous visit" } : {}, recapPill(item), link(item.link, item.title), " ",
      el("span", { class: "info", text: `· ${item.source_name} · ${ago(item.published)}` })));
  }
  ul.append(el("li", { class: "share-li" }, shareButton(c)));
  row.append(ul);
  // The incident a link pointed to: kept open, and locked on for a moment (resumed, not replayed, when
  // the list is drawn again).
  if (state.target && c.items.some((i) => i.id.startsWith(state.target))) {
    row.open = true;
    const elapsed = Date.now() - state.targetAt;
    if (elapsed < TARGET_MS) { row.classList.add("target"); row.style.setProperty("--target-delay", `${-elapsed}ms`); }
  }
  return row;
}

function renderIncidents(period) {
  const box = $("incidents");
  // Same definition as the "incidents" key figure: Swiss-related stories whose headline reports an
  // incident. All of them, the most recently reported first, so the list and the figure always agree.
  const F = figures(), byId = swissStories(period);
  const all = F ? F.incident_stories.map((id) => byId.get(id)).filter(Boolean)
    : [...byId.values()].filter((c) => c.latest.category === "incident")
        .sort((a, b) => b.newest.published.localeCompare(a.newest.published) || b.sources.size - a.sources.size);
  // A place picked on the map: its incidents only, with a chip to see them all again.
  const list = state.place ? all.filter((c) => clusterInPlace(c, state.place)) : all;
  box.replaceChildren();
  // The figure counts incidents that began in the period; the log also lists later articles on earlier
  // ones (marked "since …"). Said here, so the log and the figure never seem to disagree.
  const followUps = F && !state.place ? all.length - (F.incidents || 0) : 0;
  if (followUps > 0) {
    box.append(el("p", { class: "inc-follow", text: `${F.incidents} new · ${followUps} follow-up${followUps > 1 ? "s" : ""} of earlier incidents` }));
  }
  // Since the previous visit: new incidents and known ones with new articles, said once in the band at the
  // top (index.html, #p-visit); it leads to this log.
  if (VISIT.prev !== null && !state.place) {
    const sts = all.map(storyStatus).filter(Boolean);
    const nNew = sts.filter((x) => x.kind === "new").length, nUpd = sts.length - nNew;
    const s = (n) => (n > 1 ? "s" : "");
    const what = nNew && nUpd ? `${nNew} new · ${nUpd} updated incident${s(nUpd)}`
      : nNew ? `${nNew} new incident${s(nNew)}` : `${nUpd} incident${s(nUpd)} updated`;
    // "since your visit at 10:23", shortened on a phone to "since 10:23" (style.css, .v-long).
    const when = visitLabel(VISIT.prev), prep = /^\d/.test(when) ? (when.includes(":") ? "at " : "on ") : "";
    $("p-visit-text").replaceChildren(`${what} since `, el("span", { class: "v-long", text: `your visit ${prep}` }), when);
    $("p-visit").hidden = !sts.length;
  }
  if (state.place) {
    const clear = el("button", { type: "button", class: "chip active inc-place", "aria-label": `Remove the ${state.place} filter` },
      `${state.place} · ${list.length} of ${all.length}`, el("b", { text: "✕" }));
    clear.addEventListener("click", () => selectPlace(null, false));
    box.append(clear);
  }
  const today = list.filter((c) => dayKey(Date.parse(c.newest.published)) === dayKey(Date.now())).length;
  const first = Math.min(list.length, Math.max(INC_MIN, Math.min(today, INC_MAX)));
  const more = $("inc-more");
  const grid = box.closest(".grid");
  // Opened on purpose, the list may run longer than the map beside it: the map panel then keeps its own height.
  grid.classList.toggle("inc-open", state.incOpen && list.length > first);
  if (!list.length) {
    more.hidden = true;
    box.append(el("p", { class: "empty", text: "no Swiss incident story in this period" }));
    return;
  }
  // Beside the map (wide screens), older stories fill the room left under today's, up to INC_MAX lines,
  // as long as the list stays within the map's own height.
  const fill = !state.incOpen && !NARROW;
  let day = null, group = null;
  const rows = [];
  for (const c of state.incOpen ? list : list.slice(0, fill ? Math.max(first, Math.min(list.length, INC_MAX)) : first)) {
    const t = Date.parse(c.newest.published), key = dayKey(t);
    if (key !== day) {
      day = key;
      const n = list.filter((x) => dayKey(Date.parse(x.newest.published)) === key).length;
      box.append(el("div", { class: "inc-day" }, el("span", { text: dayLabel(t) }),
        el("span", { text: `${n} ${n > 1 ? "stories" : "story"}` })));
      group = el("div", { class: "inc-group" });
      box.append(group);
    }
    const row = incidentLine(c, F && F.incident_started ? F.incident_started[c.items[0].cluster] : null);
    group.append(row);
    rows.push(row);
  }
  if (fill && rows.length > first) {
    grid.classList.add("inc-measure");
    const room = grid.querySelector(".map-panel").offsetHeight, panel = box.closest(".inc-panel");
    // Down to 4 lines (all of today's, up to INC_MAX): the log ends with the map, the rest one click away.
    const floor = Math.max(4, Math.min(today, INC_MAX));
    while (rows.length > floor && panel.offsetHeight > room) {
      const row = rows.pop(), g = row.parentElement;
      row.remove();
      if (!g.children.length) { g.previousElementSibling.remove(); g.remove(); }
    }
    grid.classList.remove("inc-measure");
  }
  const shown = state.incOpen ? list.length : rows.length;
  const hiddenToday = state.incOpen ? 0 : Math.max(0, today - shown);
  more.hidden = state.incOpen ? list.length <= first : list.length <= shown;
  more.textContent = state.incOpen ? "show less"
    : `show ${list.length - shown} older` + (hiddenToday ? ` · ${hiddenToday} from today` : "");
  more.classList.toggle("alert", !state.incOpen && hiddenToday > 0);
}

function barChart(container, series, opts) {
  // series: [{label, values: [{key, value, color}]}] stacked
  container.replaceChildren();
  // Draw at the container's real width so axis text is never stretched.
  const W = Math.max(280, Math.round(container.clientWidth || 600)), H = Math.round(container.clientHeight) || opts.height || 150, padL = opts.padL || 26, padB = 18, padT = 6;
  const total = series.map((s) => s.values.reduce((a, v) => a + v.value, 0));
  // Counts: whole steps, at least 4. Shares (opts.unit): a round step such as 0.25 or 0.5.
  const step = opts.unit ? niceStep(Math.max(...total, 1e-6) / 4) : Math.ceil(Math.max(4, ...total) / 4);
  // Shares: only as many gridlines as the highest value needs (1.28 % stops at 1.5 %, not 2 %), so the
  // line fills the chart. Counts keep four steps.
  const ticks = opts.unit ? Math.max(2, Math.ceil(Math.max(...total, 1e-6) / step - 1e-9)) : 4;
  const nice = step * ticks;
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H });
  for (let i = 0; i <= ticks; i++) {
    const y = padT + (H - padT - padB) * (1 - i / ticks);
    root.append(svg("line", { x1: padL, x2: W, y1: y, y2: y, class: "gridline" }));
    const t = svg("text", { x: padL - 6, y: y + 3, "text-anchor": "end", class: "axis" });
    t.textContent = opts.unit ? `${+(step * i).toFixed(2)}${opts.unit}` : String(step * i);
    root.append(t);
  }
  const overlay = [];
  if (opts.baseline) {
    // Reference level (e.g. the usual value), dashed across the chart over the bars, with a label.
    const y = padT + (H - padT - padB) * (1 - Math.min(opts.baseline.value, nice) / nice);
    const line = svg("line", { x1: padL, x2: W, y1: y, y2: y, class: "baseline" });
    const tip = svg("title");
    tip.textContent = opts.baseline.label;
    line.append(tip);
    overlay.push(line);
  }
  if (opts.threshold && opts.threshold.value <= nice) {
    // The level above which a day counts as unusual: a thin dotted red line, only when it fits the scale
    // (a quiet period keeps its own scale instead of being squashed under a line nobody reaches).
    const y = padT + (H - padT - padB) * (1 - opts.threshold.value / nice);
    const line = svg("line", { x1: padL, x2: W, y1: y, y2: y, class: "threshold" });
    const tip = svg("title");
    tip.textContent = opts.threshold.label;
    line.append(tip);
    overlay.push(line);
  }
  const slot = (W - padL) / series.length, bw = Math.max(1, slot * 0.72);
  if (opts.partial) {
    // Days before collection started: shaded and labelled, so nobody reads them as a trend.
    // A shaded zone (no frame, which read as the chart's border) and a marker where collection starts.
    const pw = opts.partial * slot;
    root.append(svg("rect", { x: padL, y: padT, width: pw, height: H - padT - padB, class: "partial" }));
    if (opts.partial < series.length) {
      root.append(svg("line", { x1: padL + pw, x2: padL + pw, y1: padT, y2: H - padB, class: "partial-edge" }));
    }
    // The label inside the shaded zone only: the long one where it fits, a short one in a single narrow
    // column (7 days: one day before the start), none below that.
    const label = pw > 250 ? "incomplete · collection starts here →" : pw > 84 ? "incomplete →" : "";
    if (label) {
      const t = svg("text", { x: padL + pw - 6, y: padT + 14, "text-anchor": "end", class: "partial-label" });
      t.textContent = label;
      root.append(t);
    }
  }
  // No more date labels than the width can hold (about 56 px each), so they never overlap on a phone.
  const fit = Math.max(2, Math.floor((W - padL) / 56));
  const every = Math.ceil(series.length / Math.min(opts.labels || 8, fit));
  const tops = [], cols = [];
  series.forEach((s, idx) => {
    cols[idx] = [];
    let y = H - padB;
    const x = padL + idx * slot + (slot - bw) / 2;
    for (const v of s.values) {
      if (!v.value) continue;
      const h = ((H - padT - padB) * v.value) / nice;
      y -= h;
      const r = svg("rect", { x, y, width: bw, height: h, rx: 1.5, fill: v.color, class: "bar" });
      r.style.animationDelay = `${idx * 8}ms`;
      const tip = svg("title");
      tip.textContent = v.tip || `${s.label}: ${v.value} ${v.key}`;
      r.append(tip);
      root.append(r);
      cols[idx].push(r);
    }
    if (opts.oddBands) tops.push({ x: padL + idx * slot + slot / 2, y, v: s.values[0] });
    if (idx % every === 0) {
      const t = svg("text", { x: x + bw / 2, y: H - 4, "text-anchor": "middle", class: "axis" });
      t.textContent = s.short || s.label;
      root.append(t);
    }
  });
  if (tops.length) {
    // Unusual days (bars in red): a soft band behind each run, with its dates on top, as on the line chart.
    let run = [];
    const flush = () => {
      if (run.length) {
        const x0 = run[0].x - slot / 2, x1 = run[run.length - 1].x + slot / 2;
        root.insertBefore(svg("rect", { x: x0, y: padT, width: x1 - x0, height: H - padT - padB, class: "odd-band" }), root.firstChild.nextSibling);
        const a = run[0].v.day, b = run[run.length - 1].v.day;
        const t = svg("text", { x: Math.min(W - 30, Math.max(padL + 30, (x0 + x1) / 2)), y: Math.max(padT + 10, Math.min(...run.map((p) => p.y)) - 6),
          "text-anchor": "middle", class: "odd-label" });
        const sameMonth = a.slice(0, 7) === b.slice(0, 7);
        t.textContent = a === b ? shortDate(a) : sameMonth ? `${Number(a.slice(8))}–${shortDate(b)}` : `${shortDate(a)} – ${shortDate(b)}`;
        root.append(t);
      }
      run = [];
    };
    tops.forEach((p) => { if (p.v.color === C.crit) run.push(p); else flush(); });
    flush();
  }
  overlay.forEach((n) => root.append(n));
  // A mouse over the chart: the day under it stays bright, the others step back (style.css, .focusing).
  // The same numbers as before, in the same tooltips.
  let focused = -1;
  const focus = (idx) => {
    if (idx === focused) return;
    if (cols[focused]) cols[focused].forEach((r) => r.classList.remove("on-focus"));
    focused = idx;
    root.classList.toggle("focusing", idx >= 0);
    if (cols[idx]) cols[idx].forEach((r) => r.classList.add("on-focus"));
  };
  root.addEventListener("pointermove", (e) => {
    if (e.pointerType === "touch") return;
    const box = root.getBoundingClientRect(), x = ((e.clientX - box.left) / box.width) * W;
    const idx = Math.floor((x - padL) / slot);
    focus(x >= padL && idx < series.length && cols[idx] && cols[idx].length ? idx : -1);
  });
  root.addEventListener("pointerleave", () => focus(-1));
  if (opts.onPick) {
    // One invisible target per day, full height: easier to hit than a thin bar, and keyboard reachable.
    series.forEach((s, idx) => {
      const hit = svg("rect", { x: padL + idx * slot, y: padT, width: slot, height: H - padT - padB, class: "hit",
        tabindex: "0", role: "button", "aria-label": s.pickLabel || s.label });
      const tip = svg("title");
      tip.textContent = s.pickLabel || s.label;
      hit.append(tip);
      hit.addEventListener("click", () => opts.onPick(s));
      hit.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); opts.onPick(s); } });
      root.append(hit);
    });
  }
  container.append(root);
}

function ordinal(n) {
  const s = n % 100 >= 11 && n % 100 <= 13 ? "th" : ({ 1: "st", 2: "nd", 3: "rd" })[n % 10] || "th";
  return `${n}${s}`;
}

function niceStep(x) {
  const p = 10 ** Math.floor(Math.log10(x)), m = x / p;
  return (m <= 1 ? 1 : m <= 2 ? 2 : m <= 2.5 ? 2.5 : m <= 5 ? 5 : 10) * p;
}

/* Cloudflare Radar: Switzerland's share of the web attacks Cloudflare mitigated worldwide, per day.
   A share of a total, not a count; the target is the billing country of the site under attack. */
function renderRadar() {
  const box = $("radar-chart"), sum = $("radar-sum");
  const daily = (RADAR && RADAR.daily) || {};
  const days = Object.keys(daily).sort();
  if (!days.length) {
    box.replaceChildren(el("p", { class: "empty", text: "No data yet." }));
    sum.textContent = "";
    return;
  }
  const last = days[days.length - 1];
  // Usual level: the median over the whole stored history (up to 90 days). A day above twice that
  // level is marked as unusual.
  const shares = days.map((d) => daily[d].share).sort((a, b) => a - b);
  const typical = shares[Math.floor(shares.length / 2)];
  const unusual = (v) => typical > 0 && v > 2 * typical;
  const series = [];
  for (let i = state.days - 1; i >= 0; i--) {
    const key = new Date(Date.parse(last) - i * 86400e3).toISOString().slice(0, 10);
    const row = daily[key];
    const share = row ? row.share : 0;
    series.push({
      key, label: shortDate(key), short: state.days === 7 ? weekdayDate(key) : shortDate(key),
      pickLabel: (row ? `${shortDate(key)}: ${row.rank ? `rank ${row.rank}` : "not in the top 100"} · ${share.toFixed(2)} %`
                      + (unusual(share) ? " · unusual" : "") : `${shortDate(key)}: no data`) + " · click to see the news around this day",
      values: [{ key: "share", day: key, value: share, color: unusual(share) ? C.crit : C.blue,
        tip: row ? `${shortDate(key)}: ${row.rank ? `rank ${row.rank}` : "not in the top 100"} · ${share.toFixed(2)} % of mitigated web attacks`
                   + (unusual(share) ? ` · unusual (over twice the typical ${typical.toFixed(2)} %)` : "")
                 : `${shortDate(key)}: no data` }],
    });
  }
  // One bar per day: the chart is read day by day (unusual days in red, a click shows that day's news).
  barChart(box, series, { height: 190, labels: state.days === 7 ? 7 : 10, unit: " %", padL: 40, oddBands: true,
    baseline: { value: typical, label: `typical level: ${typical.toFixed(2)} % (90-day median)` },
    threshold: { value: 2 * typical, label: `unusual above ${(2 * typical).toFixed(2)} % (twice the 90-day median)` },
    onPick: (s) => selectDay(s.key) });

  // Average over the period, typical rank, and the period before when the history covers it.
  const avg = (keys) => keys.reduce((a, k) => a + daily[k].share, 0) / keys.length;
  const span = (from, n) => days.filter((d) => d <= from && Date.parse(from) - Date.parse(d) < n * 86400e3);
  const now = span(last, state.days);
  const before = span(new Date(Date.parse(last) - state.days * 86400e3).toISOString().slice(0, 10), state.days);
  // The rank reads better than a share: it leads, the share follows.
  const rankOf = (keys) => {
    const r = keys.map((k) => daily[k].rank).filter(Boolean).sort((a, b) => a - b);
    return r.length ? r[Math.floor(r.length / 2)] : null;
  };
  const rank = rankOf(now), rankBefore = rankOf(before);
  const odd = now.filter((k) => unusual(daily[k].share)).length;
  // Short, every fact kept: the rank, the share of all attacks blocked, the period before, unusual days.
  // The rank and the verdict lead above the chart; below, only the share and the period before.
  const parts = [`${avg(now).toFixed(2)} % of the web attacks blocked worldwide`];
  if (before.length >= state.days * 0.8) parts.push(`previous ${state.days} days: ${rankBefore ? `${ordinal(rankBefore)}, ` : ""}${avg(before).toFixed(2)} %`);
  const text = parts.join(" · ") + ".";
  sum.textContent = text;
  // The answer first, in words, above the chart: the bars of a quiet week look alike, so the chart alone
  // does not say whether anything happened. Rank, then the verdict for the period.
  const head = $("radar-head");
  if (head) {
    head.replaceChildren(
      el("b", { class: "rank", text: rank ? ordinal(rank) : "–" }),
      el("span", { text: rank ? " most targeted country" : " outside the top 100" }),
      el("span", { class: `verdict ${odd ? "odd" : "calm"}`,
        text: odd ? `${odd} unusual ${odd > 1 ? "days" : "day"}` : `normal ${state.days === 7 ? "week" : "period"}` }));
  }
}

function renderDaily(period) {
  // Swiss-related stories that began in the period, on the day of their first article (as the figures).
  const byDay = new Map();
  const starts = storyStarts((i) => i.swiss);
  const since = dataTime() - state.days * 86400e3;
  for (const c of clusters(period.filter((i) => i.swiss))) {
    const begun = starts.get(c.items[0].cluster);
    if (begun < since) continue;  // a continuing story: counted on the day it began, before the period
    const day = localDay(begun);
    const row = byDay.get(day) || { incident: 0, other: 0 };
    row[c.latest.category === "incident" ? "incident" : "other"]++;
    byDay.set(day, row);
  }
  // 7 and 30 days: one bar per day. 90 days: one bar per week (blocks of 7 days ending today), since 90
  // bars of a few pixels on counts of 0 to 15 only make a nervous comb.
  const span = state.days >= 90 ? 7 : 1;
  const weekly = span > 1;
  $("h-daily").textContent = weekly ? "Stories per week" : "Stories per day";
  $("daily-unit").textContent = weekly ? "by week of their first article (7-day blocks ending today)." : "on the day of their first article.";
  $("daily-chart").setAttribute("aria-label", weekly ? "Cyber stories per week" : "Cyber stories per day");
  const start = coverageStart();
  const startDay = start === null ? "" : localDay(start);
  const series = [];
  let partial = 0;
  // The period is a rolling window (like the figures): it reaches into the day it starts, so that day
  // has its bar too, or the chart would miss the stories begun early in the window.
  const all = localDays(since, dataTime()), nDays = all.length;
  for (let end = 0; end < nDays; end += span) {  // offsets in days back from the data's day, newest block first
    const first = Math.min(nDays - 1, end + span - 1);  // the oldest block may be shorter
    const days = all.slice(nDays - 1 - first, nDays - end);
    const row = { incident: 0, other: 0 };
    for (const key of days) { const r = byDay.get(key); if (r) { row.incident += r.incident; row.other += r.other; } }
    const from = days[0], to = days[days.length - 1];
    // Shaded part: whole blocks before the collection start, plus the share of the block it starts in.
    partial += days.filter((k) => k < startDay).length / days.length;
    series.unshift({
      key: to,
      label: weekly ? `${shortDate(from)} – ${shortDate(to)}` : shortDate(to),
      // A week: every day, by its weekday ("Mon 14"), as a week is thought of.
      short: weekly ? shortDate(from) : state.days === 7 ? weekdayDate(to) : shortDate(to),
      values: [
        { key: "other stories", value: row.other, color: C.blue },
        { key: "incidents", value: row.incident, color: C.crit },
      ],
    });
  }
  barChart($("daily-chart"), series, { height: 190, labels: state.days === 7 ? series.length : weekly ? 7 : 10, partial });
}

// Weeks of claims over twice the median week (and at least 5): an unusual stretch, as the Radar's days.
function unusualWeeks(weekly) {
  const counts = weekly.map((w) => w.count).sort((a, b) => a - b), n = counts.length;
  const median = n ? (n % 2 ? counts[(n - 1) / 2] : (counts[n / 2 - 1] + counts[n / 2]) / 2) : 0;
  return { median, odd: weekly.map((w) => w.count >= 5 && w.count > 2 * median) };
}

// Claims posted since the reader's previous visit (none on a first visit, as for stories), among the latest
// eight the collector keeps: "8+" beyond.
// Claims of the last 24 hours: marked on the tile and in the list, the same for every reader (the map's rule
// for incidents). Not "since your visit": a claim is read every two hours, often after a visit that came
// later than its time, and was then never marked (21.12.2026: a Swiss claim at 18:57, unseen).
const CLAIM_FRESH_MS = 24 * 3600e3;
const freshClaim = (c) => Date.now() - Date.parse(c.at) <= CLAIM_FRESH_MS;
const newClaims = (rw) => (rw.latest_claims || []).filter(freshClaim).length;

function renderRansomware() {
  const rw = STATS.ransomware;
  const chart = $("rw-chart");
  if (!rw) { chart.replaceChildren(el("p", { class: "empty", text: "No data yet." })); return; }
  const { median, odd } = unusualWeeks(rw.weekly);
  barChart(chart, rw.weekly.map((w, k) => ({
    label: `Week of ${shortDate(w.week)}${odd[k] ? " · unusual" : ""}`, short: shortDate(w.week),
    values: [{ key: "claims", value: w.count, color: odd[k] ? C.crit : C.warn }],
  })), { height: 150, labels: 7 });

  // The alert: the last weeks are unusual. How many claims, the usual week, and the group behind most of
  // them (with its profile), when one group posted at least 40 % of them.
  const alert = $("rw-alert");
  let k = odd.length;
  while (k > 0 && odd[k - 1]) k--;
  const recent = rw.weekly.slice(k);
  alert.hidden = !recent.length;
  if (recent.length) {
    const total = recent.reduce((sum, w) => sum + w.count, 0), groups = new Map();
    // The groups are known for the weeks of the last 30 days: the share is said of those weeks' claims only.
    const known = recent.filter((w) => w.groups), knownTotal = known.reduce((sum, w) => sum + w.count, 0);
    for (const w of known) for (const [g, n] of Object.entries(w.groups)) groups.set(g, (groups.get(g) || 0) + n);
    const [top, count] = [...groups.entries()].sort((a, b) => b[1] - a[1])[0] || [];
    const span = recent.length === 1 ? "this week" : `in ${recent.length} weeks`;
    // Factual and short: the rule, the claims, the median week, the leading group's count (named from 40 %).
    alert.replaceChildren(el("span", { class: "ping-inline inc", "aria-hidden": "true" }), el("b", { text: `Over 2× the median (${Math.round(median)}/week): ` }),
      `${total} claims ${span}`,
      ...(top && count / knownTotal >= 0.4 ? [` · ${count}${knownTotal === total ? "" : " in 30 days"} by `,
        el("a", { class: "g", href: `https://www.ransomware.live/group/${encodeURIComponent(top)}`, rel: "noopener noreferrer",
          title: `${top}'s profile on ransomware.live`, text: `${top} ↗` })] : []));
  }

  // link(name): the group's profile on ransomware.live (background, techniques, exploited flaws).
  const fill = (id, rows, link) => {
    // The five largest, and any tied with the fifth (no cut between equal counts); the rest is on ransomware.live.
    const cut = rows.length > 5 ? rows[4].count : 0;
    rows = rows.filter((r, i) => i < 5 || r.count === cut);
    const box = $(id), max = Math.max(1, ...rows.map((r) => r.count));
    box.replaceChildren();
    if (!rows.length) { box.append(el("li", {}, el("span", { text: "–" }))); return; }
    for (const r of rows) {
      const bar = el("i");
      bar.style.width = `${(100 * r.count) / max}%`;
      const name = link && r.name !== "unknown"
        ? el("a", { href: link(r.name), rel: "noopener noreferrer", title: `${r.name} on ransomware.live`, text: r.name })
        : el("span", { text: r.name });
      box.append(el("li", {}, bar, name, el("b", { text: String(r.count) })));
    }
  };
  fill("rw-groups", rw.top_groups_90d || [], (g) => `https://www.ransomware.live/group/${encodeURIComponent(g)}`);
  // The latest claims: date, group, sector, and the group's page at the source, which lists them with the
  // victims' names. None here: the site names no victim of a claim. Before the first collection that keeps
  // them, the sectors as before.
  const claims = (rw.latest_claims || []).slice(0, 5);
  $("rw-right-head").textContent = claims.length ? "latest claims · not confirmed" : "sectors · 90d";
  if (!claims.length) fill("rw-sectors", rw.top_sectors_90d || []);
  else {
    $("rw-sectors").classList.add("claims");
    $("rw-sectors").replaceChildren(...claims.map((c, k) => {
      const isNew = freshClaim(c);
      // New: the map's ping and the time since it was posted ("3 h ago"), instead of its date.
      const li = el("li", { class: isNew ? "new" : "", title: isNew ? "posted in the last 24 hours" : null },
        isNew ? el("span", { class: "ping-inline warn", "aria-hidden": "true" }) : null,
        el("span", { class: "d", text: isNew ? ago(c.at) : shortDate(c.at) }),
        el("span", { class: "g", text: c.group }),
        el("span", { class: "s", text: c.sector || "sector not given" }),
        el("a", { href: `https://www.ransomware.live/group/${encodeURIComponent(c.group)}`, rel: "noopener noreferrer",
          title: `${c.group}'s claims on ransomware.live`, "aria-label": `${c.group}'s claims on ransomware.live`, text: "↗" }));
      li.style.setProperty("--i", k);  // rows come in one after another (style.css)
      return li;
    }));
  }
  const attr = safeHref(rw.attribution);
  if (attr) $("rw-attr").href = attr;
}

function feedClusters(period) {
  const q = state.q.trim().toLowerCase();
  return clusters(period.filter((i) =>
    (!state.swiss || i.swiss) &&
    (!state.source || i.source === state.source) &&
    (!q || i.title.toLowerCase().includes(q))))
    .filter((c) => !state.place || clusterInPlace(c, state.place))
    .filter((c) => !state.day || c.items.some((i) => nearDay(i.published, state.day)))
    .sort((a, b) => b.newest.published.localeCompare(a.newest.published));
}

function renderFeed(period) {
  const all = feedClusters(period);
  const counts = {};
  for (const c of all) counts[c.latest.category] = (counts[c.latest.category] || 0) + 1;
  // "All" leaves out the Other stories (context pieces, not news) while nothing is searched or filtered;
  // they stay one click away under their own chip, and a search or filter shows them again.
  const browsing = !state.q.trim() && !state.source && !state.place && !state.day;
  const shown = (c) => !browsing || c.latest.category !== "other";
  counts.all = all.filter(shown).length;

  const chips = $("chips");
  chips.replaceChildren();
  for (const [key, label] of CATS) {
    const b = el("button", { type: "button", class: "chip" + (state.cat === key ? " active" : ""), "aria-pressed": String(state.cat === key) },
      label, el("b", { text: String(counts[key] || 0) }));
    b.addEventListener("click", () => { state.cat = key; state.shown = PAGE; refilter($("chips")); });
    chips.append(b);
  }

  const list = all.filter((c) => (state.cat === "all" ? shown(c) : c.latest.category === state.cat));
  $("feed-count").textContent = `(${list.length})`;
  const pf = $("place-filter");
  pf.replaceChildren();
  if (state.place) {
    const clear = el("button", { type: "button", class: "chip active", "aria-label": `Remove the ${state.place} filter` },
      `place: ${state.place}`, el("b", { text: "✕" }));
    clear.addEventListener("click", () => selectPlace(null, false));
    pf.append(clear);
  }
  if (state.day) {
    const clear = el("button", { type: "button", class: "chip active", "aria-label": `Remove the ${shortDate(state.day)} filter` },
      `around ${shortDate(state.day)}`, el("b", { text: "✕" }));
    clear.addEventListener("click", () => selectDay(null));
    pf.append(clear);
  }
  const feed = $("feed");
  feed.replaceChildren();
  // A filter picked by the reader: the whole list eases in, every time (items already seen do not
  // animate on their own, so a second toggle used to change the list without any motion).
  if (FEED_REFILTER) {
    FEED_REFILTER = false;
    feed.classList.remove("refilter");
    void feed.offsetWidth;
    feed.classList.add("refilter");
  } else {
    feed.classList.remove("refilter");  // a live update: only the stories new to the list ease in
  }
  if (!list.length) feed.append(el("li", {}, el("span"), el("p", { class: "empty", text: "nothing matches these filters" })));
  for (const c of list.slice(0, state.shown)) {
    const item = c.latest;
    const others = [...c.sources].filter((s) => s !== item.source_name);
    const seen = FEED_SEEN.has(item.link);
    FEED_SEEN.add(item.link);
    const st = storyStatus(c), fresh = st && st.kind === "new";
    const li = el("li", { class: [seen ? "old" : "", fresh ? "fresh" : ""].join(" ").trim() || undefined },
      el("span", { class: `cat ${item.category}`, text: TAG_LABEL[item.category] || item.category }),
      el("div", {},
        el("div", { class: "title" }, statusPill(st), recapPill(item), link(item.link, item.title)),
        el("div", { class: "info" },
          el("span", { class: "lang", text: (item.lang || "").toUpperCase() }),
          // The source and the time of the article shown; the story's latest article, if another, after it.
          el("span", { class: "src", text: item.source_name }),
          el("span", { text: ago(item.published) }),
          c.newest !== item && c.newest.published > item.published ? el("span", { text: `updated ${ago(c.newest.published)}` }) : null,
          // Three outlets, then how many more, on one line; the opened story lists them all.
          others.length ? el("span", { title: others.join(", "), text: `also: ${others.slice(0, 3).join(", ")}${others.length > 3 ? ` +${others.length - 3}` : ""}` }) : null)));
    if (fresh) glow(li, `feed:${c.items[0].cluster}`);
    feed.append(li);
  }
  const more = $("more");
  more.hidden = list.length <= state.shown;
}

// The sources pill at the top opens the sources table at the bottom, and scrolls to it.
function sourcesLink() {
  const panel = $("sources-panel");
  // Straight to the table (the method text above it is long on a phone).
  const open = () => { panel.open = true; panel.querySelector("table").scrollIntoView({ behavior: REDUCED ? "auto" : "smooth", block: "start" }); };
  $("p-sources-link").addEventListener("click", (e) => { e.preventDefault(); open(); history.replaceState(null, "", "#sources-panel"); });
  if (location.hash === "#sources-panel") open();
}

function renderSources() {
  const body = $("sources");
  body.replaceChildren();
  const select = $("f-source");
  // Items kept over the last 30 days, per source: what each source actually brings.
  const since = Date.now() - 30 * 86400e3, kept30 = {};
  for (const i of ITEMS) if (Date.parse(i.published) >= since) kept30[i.source] = (kept30[i.source] || 0) + 1;
  // Sources not working first: that is what someone opening the table from the pill looks for.
  for (const s of [...(META.sources || [])].sort((a, b) => Number(a.ok) - Number(b.ok))) {
    const status = s.ok ? el("span", { class: "ok", text: "working" }) : el("span", { class: "err", text: s.error === "disabled" ? "disabled" : "unreachable" });
    const name = s.url && s.kind !== "ransomware" ? link(s.url, s.name) : el("span", { text: s.name });
    const kind = s.lang ? `${s.kind} · ${s.lang.toUpperCase()}` : s.kind;  // the outlet's language
    body.append(el("tr", {}, el("td", {}, name), el("td", { text: kind }), el("td", {}, status),
      el("td", { text: s.kind === "ransomware" ? "counts only" : s.kind === "radar" ? "shares only" : String(kept30[s.id] || 0) })));
  }
  for (const s of META.sources || []) {  // the source filter keeps the usual order
    if (s.kind !== "ransomware" && !select.querySelector(`option[value="${CSS.escape(s.id)}"]`)) {
      select.append(el("option", { value: s.id, text: s.name }));
    }
  }
}

// The latest alert of the OFCS (Federal Office for Cybersecurity) of the last 7 days, in the status bar: the
// official warning of the moment, at a glance. Its link opens the alert on the OFCS site (source and link
// asked by the OFCS). None in the last 7 days: the line is not shown.
const ALERT_DAYS = 7;
function renderAlert() {
  const a = $("p-alert");
  if (!a) return;
  const since = Date.now() - ALERT_DAYS * 86400e3;
  const latest = ITEMS.filter((i) => i.source === "ofcs" && Date.parse(i.published) >= since)
    .sort((x, y) => y.published.localeCompare(x.published))[0];
  const href = latest && safeHref(latest.link);
  a.hidden = !href;
  if (!href) return;
  a.href = href;
  a.title = `${latest.title} (OFCS, ${shortDate(latest.published.slice(0, 10))})`;
  $("p-alert-text").textContent = `${shortDate(latest.published.slice(0, 10))} · ${latest.title}`;
}

function render() {
  if (RENDERED) settle();
  renderAlert();
  const period = inPeriod(ITEMS);
  document.querySelectorAll(".periods button").forEach((b) => b.classList.toggle("active", Number(b.dataset.days) === state.days));
  const partial = partialPeriod();
  const note = $("coverage-note");
  if (partial) {
    note.hidden = false;
    note.textContent = `* Collection started on ${new Date(coverageStart()).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}: earlier days are incomplete.`;
  } else note.hidden = true;
  renderBrief();
  renderMap(period);
  renderIncidents(period);
  renderRadar();
  renderDaily(period);
  renderFeed(period);
  if (!RENDERED) holdUntilSeen();
  RENDERED = true;
}

// The charts below the fold grow when they come into view, once, instead of at load where nobody sees them
// (style.css, .wait-view). Not with reduced motion, nor without IntersectionObserver.
function holdUntilSeen() {
  if (REDUCED || !("IntersectionObserver" in window)) return;
  const panels = [...document.querySelectorAll(".chart-panel, section[aria-labelledby='h-rw']")].filter((p) => !onScreen(p));
  if (!panels.length) return;
  const seen = new IntersectionObserver((entries) => {
    for (const e of entries) {
      if (!e.isIntersecting) continue;
      e.target.classList.remove("wait-view");
      seen.unobserve(e.target);
    }
  }, { threshold: 0.3 });
  panels.forEach((p) => { p.classList.add("wait-view"); seen.observe(p); });
}


/* ---------------------------------------------------------------- key figures */

// The incident stories of the period, by cluster id (the collector's list): the map shows those only.
function incidentSet() {
  const F = figures();
  return new Set(F && F.incident_stories ? F.incident_stories : []);
}

// Leak-site claims are counted over 30 days at least: they are posted in bursts, often weeks after the attack,
// so a week says little (as on the ransomware panel). 7 and 30 days: 30; 90 days: 90.
const claimDays = () => Math.max(30, state.days);

// Leak-site claims over claimDays(), from the daily counts (the 30-day figure as the collector counts it).
function claimsInPeriod() {
  const rw = STATS.ransomware;
  if (!rw) return null;
  if (claimDays() === 30 && rw.last30 != null) return rw.last30;
  const since = new Date(dataTime() - claimDays() * 86400e3).toISOString().slice(0, 10);
  return Object.entries(rw.daily90 || {}).filter(([d]) => d > since).reduce((n, [, c]) => n + c, 0);
}

// The key figures as four tiles, each with its days drawn as small bars. Each tile leads to its panel.
// Days before the collection started are drawn as dots, not as zero: no trend is shown that the data cannot give.
function dayBars(values, color, colors, dim) {
  const W = 200, H = 30, n = values.length, gap = n > 40 ? 0.6 : 1.5, bw = W / n - gap;
  const max = Math.max(1, ...values.map((v) => v || 0));
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: "none", "aria-hidden": "true",
    "data-sum": values.reduce((a, v) => a + (v || 0), 0) });  // checked by the tests: the bars add up to the figure
  values.forEach((v, k) => {
    const x = k * (W / n);
    if (dim && dim[k] && !v) root.append(svg("rect", { x, y: H - 1, width: bw, height: 1, class: "nodata" }));
    else {
      const r = svg("rect", { x, y: H - Math.max(1.5, (v / max) * H), width: bw, height: Math.max(1.5, (v / max) * H),
        fill: (colors && colors[k]) || color, class: `${v ? "on" : "zero"}${dim && dim[k] ? " early" : ""}` });
      r.style.setProperty("--i", k);  // the bars rise one after another (style.css, .spark rect)
      root.append(r);
    }
  });
  return root;
}

// Switzerland's daily share of web attacks: bars from zero (a small move stays small), the usual level
// (the 90-day median) as a dashed line, unusual days (over twice that median) in red, as on the Radar chart.
function shareBars(values, typical, odd) {
  const W = 200, H = 30, n = values.length, gap = n > 40 ? 0.6 : 1.5, bw = W / n - gap;
  const max = Math.max(1e-9, ...values, typical * 1.25);
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: "none", "aria-hidden": "true" });
  values.forEach((v, k) => {
    const h = v ? Math.max(1.5, (v / max) * H) : 1;
    const r = svg("rect", { x: k * (W / n), y: H - h, width: bw, height: h,
      fill: odd[k] ? C.crit : C.blue, class: v ? "on" : "zero" });
    r.style.setProperty("--i", k);
    root.append(r);
  });
  if (typical > 0) {
    const y = (H - (typical / max) * H).toFixed(1);
    root.append(svg("line", { x1: 0, x2: W, y1: y, y2: y, stroke: C.line, "stroke-width": 1,
      "stroke-dasharray": "3 3", "vector-effect": "non-scaling-stroke", opacity: 0.7, class: "typical" }));
  }
  return root;
}

// The days of the period, oldest first, as "YYYY-MM-DD" (UTC, like the collector): from the day the
// period starts (a rolling window, so that first day is partly in it) to the day of the data.
// `covered`: the collection ran that day; earlier days hold only what the feeds still listed.
function periodDays() {
  const end = dataTime(), since = end - state.days * 86400e3, start = coverageStart();
  const startDay = start === null ? "" : localDay(start);
  return localDays(since, end).map((day) => ({ day, covered: day >= startDay }));
}

function renderBrief() {
  const F = figures() || {}, claims = claimsInPeriod(), partial = partialPeriod();
  // Every tile's bars add up to its figure: the bars are counted from the same data, by day.
  const days = periodDays(), dim = days.map((d) => !d.covered);
  const since = dataTime() - state.days * 86400e3;
  const byDay = (times) => {
    const m = new Map();
    for (const t of times) if (Date.parse(t) >= since) { const d = localDay(t); m.set(d, (m.get(d) || 0) + 1); }
    return days.map((d) => m.get(d.day) || 0);
  };
  const swissArticles = inPeriod(ITEMS).filter((i) => i.swiss);
  const win = `${state.days}d${partial ? "*" : ""}`;
  const tile = (id, cls, label, value, bars, sub, go, source, full) => {
    let t = $(id);
    if (!t) {
      t = el("a", { id, class: `kpi ${cls}`, href: "#" },
        // label: a string, or [optional words, words]: the optional ones are left out on narrow screens.
        el("div", { class: "k-top" }, Array.isArray(label)
          ? el("span", { class: "k-lbl" }, el("span", { class: "k-wide", text: label[0] }), label[1])
          : el("span", { class: "k-lbl", text: label }), el("span", { class: "k-win" })),
        el("b", { class: "num" }, el("span", { class: "v" })), el("div", { class: "spark" }), el("div", { class: "k-meta" }));
      t.addEventListener("click", (e) => { e.preventDefault(); goTo(go, source); });
    }
    // Ransomware and web attacks keep their own history: their period is complete whatever the collection start.
    t.querySelector(".k-win").textContent = typeof full === "string" ? full : full ? `${state.days}d` : win;
    // The figure in its own span: counting up rewrites its text, and took with it the "+N new" beside it
    // (21.12.2026: never seen on the ransomware tile, except with reduced motion, where nothing counts).
    countUp(t.querySelector(".num .v"), value);
    // A period picked by the reader: the bars of a tile whose figures changed ease in, as the charts do
    // (style.css, .switch .spark.moved); a tile the period does not change (ransomware, 7 to 30 days) stays.
    const spark = t.querySelector(".spark"), sig = `${value}|${bars.outerHTML.length}|${bars.querySelectorAll("rect").length}`;
    spark.classList.toggle("moved", spark.dataset.sig !== undefined && spark.dataset.sig !== sig);
    spark.dataset.sig = sig;
    spark.replaceChildren(bars);
    // sub: a string, or [words shown on narrow screens only, words].
    if (Array.isArray(sub)) t.querySelector(".k-meta").replaceChildren(el("span", { class: "k-narrow", text: sub[0] }), sub[1]);
    else t.querySelector(".k-meta").textContent = sub;
    return t;
  };
  // Incidents: the newest one's start, so the tile says how fresh the log is.
  const starts = Object.values(F.incident_started || {}).sort();
  const latest = starts.length ? `latest ${ago(starts[starts.length - 1])}` : "none in the period";
  const tiles = [
    // "Reported": counted from press and official reports, not every incident in Switzerland. On a phone the
    // word moves from the label (it would wrap) to the line below.
    tile("k-inc", "crit", ["reported ", "incidents"], F.incidents || 0, dayBars(byDay(Object.values(F.incident_started || {})), C.crit, null, dim),
      ["reported · ", `new · ${latest}`], "h-incidents"),
  ];
  const rwData = STATS.ransomware || {};
  if (claims != null) {
    const rw = rwData.daily90 || {};
    // The most active group, where the collector gives it for the period (30 and 90 days): a group, never a victim.
    const n = claimDays(), top = n === 30 ? rwData.top_group_30d : (rwData.top_groups_90d || [])[0];
    // Claims are known for 90 days whatever the collection start: ransomware.live keeps them. Its days are
    // calendar dates (UTC); one bar per day over claimDays(), so the bars add up to the figure.
    const rwKeys = [];
    for (let k = n - 1; k >= 0; k--) rwKeys.push(new Date(dataTime() - k * 86400e3).toISOString().slice(0, 10));
    const rwTile = tile("k-rw", "warn", "ransomware", claims, dayBars(rwKeys.map((d) => rw[d] || 0), C.warn),
      top ? `claims · top: ${top.name} (${top.count})` : "leak-site claims, not confirmed", "h-rw", null, `${n}d`);
    // Claims posted since the previous visit: "+2 new", beside the figure.
    const fresh = newClaims(rwData);
    const num = rwTile.querySelector(".num");
    num.querySelector(".rw-new")?.remove();
    if (fresh) num.append(el("span", { class: "new-pill rw-new", title: "claims posted in the last 24 hours", text: fresh >= 8 ? "8+ new" : `+${fresh} new` }));
    tiles.push(rwTile);
  }
  // Web attacks (Cloudflare Radar): Switzerland's median rank among targeted countries over the period, and
  // its daily share; a day over twice the 90-day median is unusual, in red (same rule as the Radar panel).
  const rd = (RADAR && RADAR.daily) || {}, rdays = Object.keys(rd).sort();
  if (rdays.length) {
    const sorted = rdays.map((d) => rd[d].share).sort((a, b) => a - b), typical = sorted[Math.floor(sorted.length / 2)];
    const last = rdays[rdays.length - 1], keys = [];
    for (let k = state.days - 1; k >= 0; k--) keys.push(new Date(Date.parse(last) - k * 86400e3).toISOString().slice(0, 10));
    const shares = keys.map((k) => (rd[k] ? rd[k].share : 0));
    const odd = shares.map((v) => typical > 0 && v > 2 * typical);
    const ranks = keys.map((k) => rd[k] && rd[k].rank).filter(Boolean).sort((a, b) => a - b);
    const rank = ranks.length ? ranks[Math.floor(ranks.length / 2)] : null;
    const n = odd.filter(Boolean).length;
    // The figure is the typical rank; the bars are the daily share (higher = more targeted), with the usual
    // share dashed, so a reader sees at once whether the period was quiet.
    const t = tile("k-web", "", "web attacks", 0, shareBars(shares, typical, odd),
      `typical rank · ${n ? `${n} unusual ${n > 1 ? "days" : "day"}` : "no unusual day"}`, "h-radar", null, true);
    const num = t.querySelector(".num .v");
    num.dataset.v = ""; num.textContent = rank ? ordinal(rank) : "100+";
    tiles.push(t);
  }
  tiles.push(
    // Stories: the bars are the Swiss articles per day (their sum is the "from N articles"), since a story
    // spans several days and has no single day to be counted on.
    tile("k-sto", "dim", "stories", F.stories || 0, dayBars(byDay(swissArticles.map((i) => i.published)), C.dim, null, dim),
      `from ${swissArticles.length} articles, by day`, "h-daily"));
  $("brief").replaceChildren(...tiles);
}

// Scroll to a panel; with a source, open the feed on it first.
function goTo(id, source) {
  if (source) {
    state.source = source; state.cat = "all"; state.shown = PAGE;
    $("f-source").value = state.source;
    renderFeed(inPeriod(ITEMS));
  }
  $(id).closest("section").scrollIntoView({ behavior: REDUCED ? "auto" : "smooth", block: "start" });
}

/* ---------------------------------------------------------------- init */

function bind() {
  document.querySelectorAll(".periods button").forEach((b) =>
    b.addEventListener("click", () => {
      if (Number(b.dataset.days) !== state.days) MAP_SCAN = true;
      state.days = Number(b.dataset.days); state.shown = PAGE;
      // A period picked by the reader: the charts and the map ease into the new period (style.css, .switch).
      // Live updates stay still (body.calm only).
      // .switch before drawing: the charts and places drawn anew animate, and the grid's glow (kept, not
      // redrawn) eases from the old period to the new one (style.css).
      document.body.classList.add("switch");
      render();
      clearTimeout(switchTimer);
      switchTimer = setTimeout(() => document.body.classList.remove("switch"), 700);
    }));
  $("f-swiss").addEventListener("change", (e) => { state.swiss = e.target.checked; state.shown = PAGE; refilter(e.target); });
  $("f-source").addEventListener("change", (e) => { state.source = e.target.value; state.shown = PAGE; refilter(e.target); });
  let timer;
  $("f-search").addEventListener("input", (e) => {
    clearTimeout(timer);
    timer = setTimeout(() => { state.q = e.target.value; state.shown = PAGE; renderFeed(inPeriod(ITEMS)); }, 150);
  });
  $("inc-more").addEventListener("click", () => { state.incOpen = !state.incOpen; renderIncidents(inPeriod(ITEMS)); });
  $("more").addEventListener("click", () => { state.shown += PAGE; renderFeed(inPeriod(ITEMS)); });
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
    const shown = Date.parse(META.generated || "");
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

// Places of the incident stories a live update brought (renderMap ripples them once).
const ARRIVED = new Set();
const incidentStories = () => new Set(clusters(ITEMS.filter((i) => i.swiss)).filter((c) => c.latest.category === "incident")
  .map((c) => c.items[0].cluster));

async function applyUpdate() {
  if (!pendingMeta || !quietMoment()) return;
  if (Date.now() - LOADED_AT > RELOAD_AFTER_MS) { location.reload(); return; }
  const meta = pendingMeta;
  pendingMeta = null;
  const [items, stats, radar] = await Promise.all([
    getJSON("data/items.json", null), getJSON("data/stats.json", null), getJSON("data/radar.json", RADAR),
  ]);
  if (!Array.isArray(items) || !stats) return;  // keep what is shown; the next check tries again
  const before = incidentStories();
  ITEMS = items; STATS = stats; META = meta; RADAR = radar;
  addExtraPlaces();
  for (const c of clusters(ITEMS.filter((i) => i.swiss))) {
    if (c.latest.category === "incident" && !before.has(c.items[0].cluster)) storyPlaces(c).forEach((n) => ARRIVED.add(n));
  }
  if (document.hidden) {
    hiddenArrivals += [...clusters(ITEMS.filter((i) => i.swiss))]
      .filter((c) => c.latest.category === "incident" && !before.has(c.items[0].cluster)).length;
    if (hiddenArrivals) document.title = `(${hiddenArrivals}) ${BASE_TITLE}`;
  }
  // A page open on screen all day (a wall display) never reloads nor comes back to its tab: its visit is
  // renewed here, at the quiet moment new data is shown, once it is over (resumeVisit).
  if (!document.hidden) resumeVisit();
  renderStatus();
  renderSources();
  renderRansomware();
  renderTicker();
  render();
}

function watchForUpdates() {
  for (const type of ["scroll", "pointerdown", "keydown"]) {
    window.addEventListener(type, () => {
      lastActivity = Date.now();
      touchVisit();
      if (pendingMeta && window.scrollY < 200) applyUpdate();
    }, { passive: true });
  }
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) applyUpdate();
    else {
      // Back on the tab: the count in its title has done its job.
      hiddenArrivals = 0; document.title = BASE_TITLE;
      if (resumeVisit()) render();  // a new visit: the "new" marks are drawn again
      touchVisit();
      checkForUpdate();
    }
  });
  setInterval(() => (pendingMeta ? applyUpdate() : checkForUpdate()), CHECK_MS);
  // An update waiting for a quiet moment: retried as soon as the page has been left alone long enough.
  setInterval(() => { if (pendingMeta) applyUpdate(); }, IDLE_MS / 2);
}

async function init() {
  bind();
  boot();
  sourcesLink();
  let placesData;
  [ITEMS, STATS, META, placesData, RADAR] = await Promise.all([
    getJSON("data/items.json", []), getJSON("data/stats.json", {}), getJSON("data/meta.json", {}), getJSON("data/places.json", {}),
    getJSON("data/radar.json", null),
  ]);
  setPlaces(placesData);
  state.place = placeFromHash();
  window.addEventListener("hashchange", () => {
    const id8 = incidentFromHash();
    if (id8) focusIncident(id8); else selectPlace(placeFromHash(), true);
  });
  if (!Array.isArray(ITEMS)) ITEMS = [];
  renderStatus();
  renderSources();
  renderRansomware();
  renderTicker();
  render();
  FIRST_RENDER_DONE = true;
  if (state.place) $("h-feed").scrollIntoView({ block: "start" });
  setInterval(renderStatus, 60e3);
  watchForUpdates();
  // The incident list is fitted to the map's height: measured again once the web fonts are in.
  if (document.fonts) document.fonts.ready.then(() => renderIncidents(inPeriod(ITEMS)));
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
      renderRansomware(); renderRadar(); renderDaily(inPeriod(ITEMS)); renderIncidents(inPeriod(ITEMS));
    }, 200);
  });
}

// The light theme was removed on 19.12.2026: forget a choice a reader had kept (nothing else used it).
try { localStorage.removeItem("scw-theme"); } catch (e) { /* storage off */ }

document.addEventListener("DOMContentLoaded", init);
