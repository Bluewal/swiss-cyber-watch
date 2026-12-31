/* Swiss Cyber Watch — renders the static JSON written by the collector. Eight scripts, loaded in order
   (index.html), sharing one scope: this one, the shared state and helpers, comes first.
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
  renderFeed(ITEMS);
  const shift = control.getBoundingClientRect().top - before;
  if (Math.abs(shift) > 1) window.scrollBy(0, shift);
}
const state = { days: 7, radar: 90, cat: "all", swiss: true, source: "", q: "", shown: PAGE, place: null, incOpen: false, incDay: null, day: null,
                target: null, targetAt: 0 };
let ITEMS = [], STATS = {}, META = {}, RADAR = null, REPORTS = null;
// The opening animations (map, bars, sparklines, counters) play once, on the first render. After that,
// a period switch, a filter or a resize updates the page calmly instead of replaying them.
let RENDERED = false;
function settle() { document.body.classList.add("calm"); }
// A period picked by the reader: only the block it commands moves (style.css, .moving). Live updates stay still.
function easePanel(block, draw) {
  block.classList.remove("moving");
  void block.offsetWidth;  // picked again before the end: the animation starts over
  block.classList.add("moving");
  draw();
  clearTimeout(block.moveTimer);
  block.moveTimer = setTimeout(() => block.classList.remove("moving"), 900);
}
// The blue of a switch, under the period picked (style.css, .pick): placed at once, then it slides.
function slidePicks() {
  for (const pick of document.querySelectorAll(".pick, #chips")) {
    const on = pick.querySelector("button.active");
    if (!on || !on.offsetWidth) continue;
    pick.style.setProperty("--x", `${on.offsetLeft}px`);
    pick.style.setProperty("--w", `${on.offsetWidth}px`);
    if (!pick.classList.contains("ready")) requestAnimationFrame(() => requestAnimationFrame(() => pick.classList.add("ready")));
  }
}
/* What is new to this reader: what came since they last opened the page. The pills at the top name it. Once a pill has
   been on screen for two seconds (onceRead), it stays for half an hour, reloads included, or until it is followed;
   then everything the page had is known. Until 25.12.2026 those two seconds were enough: a reload took away a pill
   the reader had not noticed.
   The browser keeps the articles of the incidents known (short ids, a few kB); it is never sent anywhere. By article,
   not by time: some incidents are recognised hours after their article was read (3 of the first 25), and a time would
   pass them over in silence. The about page has a button that turns it off and forgets the record.
   ids: known so far. base: what the marks compare with, fixed until new data comes, so no mark goes out under the
   eyes. SHOWN_KEY: what a pill has shown and since when, for the incidents (ids) and the claims (time of the latest). */
const SEEN_KEY = "scw-seen", SEEN_OFF_KEY = "scw-new-off", CLAIM_KEY = "scw-claim", SHOWN_KEY = "scw-shown", SHOWN_MS = 30 * 60e3;
const SEEN = { off: true, ids: new Set(), base: null, clusters: new Set(), feedFrom: null, oldest: new Map(), first: false };
// The other stories of the feed: new until the page is loaded again. One time is kept, the newest article shown.
const FEED_KEY = "scw-feed", FEED_FROM_KEY = "scw-feed-from";
const readAt = (i) => Date.parse(i.first_seen || i.published);
function loadFeedMark(back) {
  const last = Number(localStorage.getItem(FEED_KEY)) || 0;
  SEEN.feedFrom = (back && Number(sessionStorage.getItem(FEED_FROM_KEY))) || last || Infinity;  // first visit: nothing is new
  sessionStorage.setItem(FEED_FROM_KEY, String(SEEN.feedFrom));
  localStorage.setItem(FEED_KEY, String(ITEMS.reduce((t, i) => Math.max(t, readAt(i) || 0), last)));
  SEEN.oldest = new Map();
  for (const i of ITEMS) SEEN.oldest.set(i.cluster, Math.min(SEEN.oldest.get(i.cluster) ?? Infinity, readAt(i)));
}
function feedStatus(c) {
  if (SEEN.base === null || isIncident(c)) return storyStatus(c);
  const added = c.items.filter((i) => readAt(i) > SEEN.feedFrom).length;
  if (!added) return null;
  return c.items.some((i) => SEEN.oldest.get(i.cluster) <= SEEN.feedFrom) ? { kind: "updated", added } : { kind: "new" };
}
const short = (i) => i.id.slice(0, 8);
const isIncident = (c) => c.latest.category === "incident" && c.items.some((i) => i.swiss);
const storedSeen = () => {
  const v = localStorage.getItem(SEEN_KEY);
  if (v === null || v === "") return v === null ? null : [];
  const ids = v.split(" ").filter((x) => /^[0-9a-f]{8}$/.test(x));
  return ids.length ? ids : null;  // damaged: as a first visit, not everything new
};
// At start-up and whenever new data is shown.
function loadSeen() {
  try {
    SEEN.off = localStorage.getItem(SEEN_OFF_KEY) === "1";
    if (SEEN.off) { localStorage.removeItem(SEEN_KEY); localStorage.removeItem(CLAIM_KEY); localStorage.removeItem(FEED_KEY); localStorage.removeItem(SHOWN_KEY); sessionStorage.removeItem(FEED_FROM_KEY); }
    if (SEEN.off || !ITEMS.length) { SEEN.base = null; return; }
    let known = storedSeen();
    if (!known) {
      // First visit: nothing is new. A reader from before this rule: what came after their last activity is.
      SEEN.first = true;
      const last = (JSON.parse(localStorage.getItem("scw-visit") || "null") || {}).last || Infinity;
      known = clusters(ITEMS).filter(isIncident).flatMap((c) => c.items).filter((i) => Date.parse(i.first_seen || i.published) <= last).map(short);
      localStorage.setItem(SEEN_KEY, known.join(" "));
      localStorage.removeItem("scw-visit");
    }
    const nav = performance.getEntriesByType("navigation")[0];
    loadFeedMark(SEEN.feedFrom === null && !!nav && nav.type === "back_forward");
    known.forEach((x) => SEEN.ids.add(x));
    markSeen(shownBefore("incidents"));
    SEEN.base = new Set(SEEN.ids);
    // Looked up in all the data, not only the period shown: a known incident with a fresh article stays known.
    SEEN.clusters = new Set(ITEMS.filter((i) => SEEN.base.has(short(i))).map((i) => i.cluster));
  } catch (e) { SEEN.off = true; SEEN.base = null; /* storage blocked: no marks */ }
}
function markSeen(ids) {
  try {
    if (localStorage.getItem(SEEN_OFF_KEY) === "1") return;  // turned off meanwhile, in another tab
    // Another tab may have seen others: added up, never overwritten.
    for (const x of [...(storedSeen() || []), ...ids]) SEEN.ids.add(x);
    if (SEEN.ids.size > 3000) { const kept = new Set(ITEMS.map(short)); SEEN.ids.forEach((x) => { if (!kept.has(x)) SEEN.ids.delete(x); }); }
    localStorage.setItem(SEEN_KEY, [...SEEN.ids].join(" "));
  } catch (e) { /* blocked */ }
}
const readShown = () => { try { return JSON.parse(localStorage.getItem(SHOWN_KEY)) || {}; } catch (e) { return {}; } };
// A pill has shown these: its half hour starts, and starts again only for something it had not shown.
function setShown(kind, ids) {
  try {
    if (localStorage.getItem(SEEN_OFF_KEY) === "1") return;
    const all = readShown(), had = new Set((all[kind] || {}).ids);
    if (all[kind] && ids.every((x) => had.has(x))) return;
    localStorage.setItem(SHOWN_KEY, JSON.stringify({ ...all, [kind]: { at: Date.now(), ids } }));
  } catch (e) { /* blocked */ }
}
// What a pill showed more than half an hour ago: known from now on.
function shownBefore(kind) {
  const all = readShown(), one = all[kind];
  if (!one || !Array.isArray(one.ids) || Date.now() - one.at < SHOWN_MS) return [];
  delete all[kind];
  localStorage.setItem(SHOWN_KEY, JSON.stringify(all));
  return one.ids;
}
// Calls back once a block has been on screen for two seconds, in a tab in front. Returns how to give up.
function onceRead(node, done) {
  let timer = 0, eye = null, inView = !("IntersectionObserver" in window);
  const check = () => { clearTimeout(timer); if (inView && !document.hidden) timer = setTimeout(() => { stop(); done(); }, 2000); };
  const stop = () => { clearTimeout(timer); if (eye) eye.disconnect(); document.removeEventListener("visibilitychange", check); };
  document.addEventListener("visibilitychange", check);
  if (inView) check();
  else { eye = new IntersectionObserver((e) => { inView = e[e.length - 1].isIntersecting; check(); }, { threshold: 0.6 }); eye.observe(node); }
  return stop;
}
const isNewItem = (i) => SEEN.base !== null && !SEEN.base.has(short(i));
function storyStatus(c) {
  if (c.items[0].old) return null;  // known by the register alone (find.js): long read, never "new"
  if (SEEN.base === null || !isIncident(c)) return null;
  const added = c.items.filter(isNewItem).length;
  if (!added) return null;
  return c.items.some((i) => SEEN.clusters.has(i.cluster)) ? { kind: "updated", added } : { kind: "new" };
}
const BASE_TITLE = document.title;
let hiddenArrivals = 0;  // incidents arrived while the tab was in the background: shown in its title

const FEED_SEEN = new Set();  // feed lines already shown: only new lines fade in

const $ = (id) => document.getElementById(id);

// iOS Safari shows :active (the press feedback) only on pages that listen to touches.
document.addEventListener("touchstart", () => {}, { passive: true });

// The interface's texts, in the reader's language (lang/fr.js); a headline goes through link(), as written.
const SAY = (text) => (window.SAY ? window.SAY(text) : text);
function el(tag, attrs, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") node.className = v;
    else if (k === "text") node.textContent = SAY(String(v));
    else if (k === "raw") node.textContent = v;
    else node.setAttribute(k, v);
  }
  for (const child of children) if (child != null) node.append(typeof child === "string" ? SAY(child) : child);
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

/* A link out opens in a new tab: the dashboard stays where it was, with its period and its place. */
function link(url, text) {
  const href = safeHref(url);
  return href ? el("a", { href, target: "_blank", rel: "noopener noreferrer", raw: text }) : el("span", { raw: text });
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

// A way to write dates, prepared once: preparing it at every call took a quarter of the page's start on a slow phone.
const dateWriter = (options) => {
  const f = new Intl.DateTimeFormat("en-GB", options);
  return (date) => (Number.isNaN(date.getTime()) ? "Invalid Date" : f.format(date));
};
const DAY_MONTH = { day: "numeric", month: "short" };
const writeDay = dateWriter({ ...DAY_MONTH, timeZone: "UTC" }), writeLocalDay = dateWriter(DAY_MONTH);
const writeWeekday = dateWriter({ weekday: "short", day: "numeric", timeZone: "UTC" });
const writeHeading = dateWriter({ weekday: "short", ...DAY_MONTH });

// A day ("2026-12-19") is a calendar date, shown as written; a time is shown in the reader's time zone.
function shortDate(iso) {
  return (/^\d{4}-\d{2}-\d{2}$/.test(iso) ? writeDay : writeLocalDay)(new Date(iso));
}

// A calendar day ("2026-12-14") as its weekday and day of the month: "Mon 14".
function weekdayDate(day) {
  return writeWeekday(new Date(day));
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
  // From the value shown to the new one (21 -> 34); a newer call takes over a running one. At load the figure is
  // there at once: counting from zero showed a false number for half a second, another at every refresh (22.12.2026).
  const first = !node.dataset.v, from = Number(node.dataset.v) || 0;
  node.dataset.v = String(value);
  const run = (node._run = (node._run || 0) + 1);
  if (first || REDUCED || !Number.isFinite(value) || value === from) { node.textContent = String(value); return; }
  const start = performance.now(), dur = 350;
  const step = (t) => {
    if (node._run !== run) return;
    // t is the start of the frame, sometimes a little before start: never below zero (a tile showed "-5" for a moment).
    const p = Math.max(0, Math.min(1, (t - start) / dur));
    node.textContent = String(Math.round(from + (value - from) * (1 - Math.pow(1 - p, 3))));
    if (p < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

// One more try after a moment: a file that failed once (a train tunnel, a passing error) must not leave a hole.
async function getJSON(path, fallback, again = true) {
  try {
    const res = await fetch(path, { cache: "no-cache" });
    if (!res.ok) throw new Error(res.status);
    return await res.json();
  } catch (e) {
    if (!again) return fallback;
    await new Promise((done) => setTimeout(done, 1500));
    return getJSON(path, fallback, false);
  }
}

/* ---------------------------------------------------------------- data */

// Collection started on this date; before it, feeds only gave their latest items.
function coverageStart() {
  const t = Date.parse(STATS.collection_start || "");
  return Number.isFinite(t) ? t : null;
}

function partialPeriod(days = state.days) {
  const start = coverageStart();
  return start !== null && start > periodStart(days);
}

// Periods are counted from the time the data was collected, like the figures the collector computes.
const dataTime = () => Date.parse((STATS.periods || {}).generated || META.generated || "") || Date.now();
// The figures of a period (the one picked, for the log and the map), counted once by the collector (stats.json, periods).
const figures = (days = state.days) => (STATS.periods || {})[String(days)] || null;
// Swiss-related stories of a period, by cluster id: what the collector's figures refer to.
const swissStories = (period) => new Map(clusters(period.filter((i) => i.swiss)).map((c) => [c.items[0].cluster, c]));

// Where a period starts: the first of its whole Swiss days, today included, as the collector counted it.
const periodStart = (days = state.days) => Date.parse((figures(days) || {}).since || "") || dataTime() - days * 86400e3;

function inPeriod(items) {
  const since = periodStart();
  return items.filter((i) => Date.parse(i.published) >= since);
}

// Headline shown for a story: French, then English, then German, then Italian; the newest within a language.
const LANG_RANK = { fr: 0, en: 1, de: 2, it: 3 };

// The outlet, not the feed it was read in: "ICTjournal (news)" and "ICTjournal (articles)" are one, as in the register.
const outlet = (item) => item.source_name.replace(/\s*\([^)]*\)$/, "");

// The headline for a set of articles of one story. An incident report first (a story with one is an incident), a recap
// after the others, then French, English, German, then the newest: same rule as lead_item() in collector/outputs.py.
const leadOf = (list) => [...list].sort((a, b) =>
  (a.category !== "incident") - (b.category !== "incident") || !!a.recap - !!b.recap
  || (LANG_RANK[a.lang] ?? 3) - (LANG_RANK[b.lang] ?? 3) || b.published.localeCompare(a.published))[0];
function clusters(items) {
  const map = new Map();
  for (const item of items) {
    if (!map.has(item.cluster)) map.set(item.cluster, []);
    map.get(item.cluster).push(item);
  }
  return [...map.values()].map(storyOf);
}
function storyOf(list) {
  list.sort((a, b) => (a.published < b.published) - (a.published > b.published));
  // latest = the headline to display; newest = the most recent article, for ordering and dates.
  return { items: list, latest: leadOf(list), newest: list[0], sources: new Set(list.map(outlet)) };
}
