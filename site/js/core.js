/* Swiss Cyber Watch — renders the static JSON written by the collector. Seven scripts, loaded in order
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
const state = { days: 7, radar: 90, cat: "all", swiss: true, source: "", q: "", shown: PAGE, place: null, incOpen: false, day: null,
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
  for (const pick of document.querySelectorAll(".pick")) {
    const on = pick.querySelector("button.active");
    if (!on || !on.offsetWidth) continue;
    pick.style.setProperty("--x", `${on.offsetLeft}px`);
    pick.style.setProperty("--w", `${on.offsetWidth}px`);
    if (!pick.classList.contains("ready")) requestAnimationFrame(() => requestAnimationFrame(() => pick.classList.add("ready")));
  }
}
/* "New since your last visit". The browser keeps one record, the time of the visit before this one, and
   nothing else; it is never sent anywhere. A visit ends after 30 minutes away, so a reload keeps the marks;
   it also ends an hour after it began, so a page kept open and used all day does not keep marking what came
   since the morning (21.12.2026: "since your visit at 14:01" still shown at 16:51, after many reloads).
   The band at the top asks another question, what the reader has not looked at yet: `seen`, the time of the data
   shown when the incident log was last on screen for a few seconds. Looked at once, it is not announced again
   (22.12.2026: "4 incidents updated" stayed for the whole visit, after a click and after a reload).
   The about page has a button that turns it off and forgets the record. */
const VISIT_KEY = "scw-visit", VISIT_OFF_KEY = "scw-new-off", VISIT_GAP_MS = 30 * 60e3, VISIT_MAX_MS = 60 * 60e3;
const VISIT = (() => {
  const out = { prev: null, off: false, touched: 0, start: 0, started: false, seen: null, since: null };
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
    out.seen = (rec && rec.seen) || null;
    out.since = out.seen ?? out.prev;  // fixed for the time the page is read: the band does not vanish under the eyes
    localStorage.setItem(VISIT_KEY, JSON.stringify({ prev: out.prev, last: now, start: out.start, seen: out.seen }));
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
  writeVisit();
}
function writeVisit() {
  try { localStorage.setItem(VISIT_KEY, JSON.stringify({ prev: VISIT.prev, last: VISIT.touched, start: VISIT.start, seen: VISIT.seen })); } catch (e) { /* blocked */ }
}
// The incident log has been looked at: on screen for five seconds, in a tab in front.
let logInView = false, seenTimer = 0;
function watchLog() {
  if (VISIT.off || !("IntersectionObserver" in window)) return;
  // In view: its first lines are past the lower fifth of the screen.
  new IntersectionObserver((entries) => { logInView = entries[entries.length - 1].isIntersecting; noteSeen(); },
    { rootMargin: "0px 0px -20% 0px" }).observe($("incidents"));
  document.addEventListener("visibilitychange", noteSeen);
}
function noteSeen() {
  clearTimeout(seenTimer);
  if (VISIT.off || !logInView || document.hidden || !ITEMS.length) return;
  seenTimer = setTimeout(() => { VISIT.seen = dataTime(); writeVisit(); }, 5e3);
}
const isNewItem = (i, since = VISIT.prev) => since !== null && Date.parse(i.first_seen || i.published) > since;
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
function storyStatus(c, since = VISIT.prev) {
  if (since === null) return null;
  const added = c.items.filter((i) => isNewItem(i, since)).length;
  if (!added) return null;
  return storyFirstSeen(c) > since ? { kind: "new" } : { kind: "updated", added };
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
  return start !== null && start > Date.now() - days * 86400e3;
}

// Periods are counted from the time the data was collected, like the figures the collector computes.
const dataTime = () => Date.parse((STATS.periods || {}).generated || META.generated || "") || Date.now();
// The figures of a period (the one picked, for the log and the map), counted once by the collector (stats.json, periods).
const figures = (days = state.days) => (STATS.periods || {})[String(days)] || null;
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
    // An incident report first (a story with one is an incident), a recap after the others, then French, English, German, then
    // the newest: same rule as lead_item() in collector/outputs.py.
    const lead = [...list].sort((a, b) =>
      (a.category !== "incident") - (b.category !== "incident") || !!a.recap - !!b.recap
      || (LANG_RANK[a.lang] ?? 3) - (LANG_RANK[b.lang] ?? 3) || b.published.localeCompare(a.published))[0];
    // latest = the headline to display; newest = the most recent article, for ordering and dates.
    return { items: list, latest: lead, newest: list[0], sources: new Set(list.map((i) => i.source_name)) };
  });
}
