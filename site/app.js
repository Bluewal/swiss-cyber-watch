/* Swiss Cyber Watch — renders the static JSON written by the collector.
   All feed text goes through textContent: nothing from a feed is ever parsed as HTML. */
"use strict";
document.documentElement.classList.add("js");
const C = { blue: "#5AA2FF", crit: "#F0563A", warn: "#D9A441" };

const CATS = [
  ["all", "All"], ["incident", "Incidents"], ["law", "Law enforcement"],
  ["advisory", "Threats & advisories"], ["policy", "Policy & government"], ["other", "Other"],
];
const TAG_LABEL = { incident: "Incident", law: "Law", advisory: "Advisory", policy: "Policy", other: "Other" };
// Feed items per page: enough to scan the latest, short enough to reach the sources and footer.
const PAGE = window.matchMedia("(max-width: 600px)").matches ? 10 : 20;
const REDUCED = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

const state = { days: 30, cat: "all", swiss: true, source: "", q: "", shown: PAGE, place: null, incOpen: false, day: null };
let ITEMS = [], STATS = {}, META = {}, RADAR = null, KEV = null;
// The opening animations (map, bars, sparklines, counters) play once, on the first render. After that,
// a period switch, a filter or a resize updates the page calmly instead of replaying them.
let RENDERED = false;
function settle() { document.body.classList.add("calm"); }
const FEED_SEEN = new Set();  // feed lines already shown: only new lines fade in

const $ = (id) => document.getElementById(id);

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
  for (const [k, v] of Object.entries(attrs || {})) node.setAttribute(k, v);
  return node;
}

function safeHref(url) {
  return /^https?:\/\//i.test(url || "") ? url : null;
}

function link(url, text) {
  const href = safeHref(url);
  return href ? el("a", { href, rel: "noopener noreferrer", text }) : el("span", { text });
}

function ago(iso) {
  const s = Math.max(0, (Date.now() - Date.parse(iso)) / 1000);
  if (s < 3600) return `${Math.max(1, Math.round(s / 60))} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  const d = Math.floor(s / 86400);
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

function shortDate(iso) {
  return new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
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

function placeCounts(period) {
  const F = figures();
  if (F) {
    const byId = swissStories(period), counts = new Map();
    for (const r of F.places) {
      const last = byId.get(r.last);
      if (!last) continue;
      counts.set(r.name, { stories: r.stories, incidents: r.incidents, last, newest: Date.parse(r.newest),
        fresh: Date.now() - Date.parse(r.newest) < 86400e3 });
    }
    return counts;
  }
  // Older data without the collector's figures: count here, the same way.
  const counts = new Map();
  // Swiss-related stories only, grouped from their Swiss-related articles: the same counting as the key figures.
  for (const c of clusters(period.filter((i) => i.swiss))) {
    for (const name of storyPlaces(c)) {
      const row = counts.get(name) || { stories: 0, incidents: 0, last: null };
      row.stories++;
      if (c.latest.category === "incident") row.incidents++;
      if (!row.last || c.newest.published > row.last.newest.published) row.last = c;
      counts.set(name, row);
    }
  }
  for (const row of counts.values()) {
    row.newest = Date.parse(row.last.newest.published);
    row.fresh = Date.now() - row.newest < 86400e3;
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
  renderFeed(inPeriod(ITEMS));
  if (scroll && state.place) $("h-feed").scrollIntoView({ behavior: REDUCED ? "auto" : "smooth", block: "start" });
}

function placeFromHash() {
  const m = /^#place-([a-z0-9-]+)$/.exec(location.hash || "");
  if (!m) return null;
  const hit = PLACES.find(([name]) => placeSlug(name) === m[1]);
  return hit ? hit[0] : null;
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
// screen readers. Sizes are in map units (the font is 10.5 px monospace, about 6.4 units a character).
function placeLabels(entries, W, H) {
  const CHAR = 6.4, placed = [];
  const points = entries.map((e) => ({ x0: e.cx - e.size - 2, y0: e.cy - e.size - 2, x1: e.cx + e.size + 2, y1: e.cy + e.size + 2 }));
  const free = (b) => b.x0 >= 0 && b.y0 >= 0 && b.x1 <= W && b.y1 <= H
    && ![...points, ...placed].some((o) => b.x0 < o.x1 && b.x1 > o.x0 && b.y0 < o.y1 && b.y1 > o.y0);
  for (const e of [...entries].sort((a, b) => b.stories - a.stories || a.name.localeCompare(b.name))) {
    const w = e.name.length * CHAR, d = e.size + 4, { cx, cy } = e;
    const spots = [
      { x: cx + d, y: cy + 3.5, anchor: "start", box: { x0: cx + d, y0: cy - 7, x1: cx + d + w, y1: cy + 5 } },
      { x: cx - d, y: cy + 3.5, anchor: "end", box: { x0: cx - d - w, y0: cy - 7, x1: cx - d, y1: cy + 5 } },
      { x: cx, y: cy - d - 1, anchor: "middle", box: { x0: cx - w / 2, y0: cy - d - 10, x1: cx + w / 2, y1: cy - d + 1 } },
      { x: cx, y: cy + d + 8, anchor: "middle", box: { x0: cx - w / 2, y0: cy + d - 2, x1: cx + w / 2, y1: cy + d + 9 } },
    ];
    const spot = spots.find((s) => free(s.box));
    if (!spot) continue;
    placed.push(spot.box);
    const label = svg("text", { x: spot.x.toFixed(1), y: spot.y.toFixed(1), "text-anchor": spot.anchor });
    label.textContent = e.name;
    e.g.append(label);
  }
}

function renderMap(period) {
  const box = $("map");
  const { dots, k } = mapDots();
  const W = 640, H = 400, x0 = 5.9 * k, x1 = 10.55 * k, y0 = 47.86, y1 = 45.76;
  const sx = (x) => ((x - x0) / (x1 - x0)) * W;
  const sy = (y) => ((y0 - y) / (y0 - y1)) * H;
  const r = Math.min(W / ((x1 - x0) / 0.05), H / ((y0 - y1) / 0.05)) * 0.36;
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}` });
  dots.forEach(([x, y]) => {
    const c = svg("circle", { cx: sx(x).toFixed(1), cy: sy(y).toFixed(1), r: r.toFixed(2), class: "px" });
    c.style.animationDelay = `${Math.round(sx(x) * 1.2)}ms`;
    root.append(c);
  });

  const counts = placeCounts(period);
  let pings = 0;
  const card = el("div", { class: "map-card", role: "status", "aria-live": "polite" });
  card.hidden = true;
  const showCard = (name, row, cx, cy, touch) => {
    const lead = row.last.latest;
    card.replaceChildren(
      el("div", { class: "mc-head" }, el("b", { text: name }),
        row.fresh ? el("span", { class: "mc-new", text: "new · 24 h" }) : null),
      el("div", { class: "mc-counts" },
        el("span", { text: `${row.stories} ${row.stories > 1 ? "stories" : "story"}` }),
        el("span", { class: row.incidents ? "crit" : "", text: `${row.incidents} incident${row.incidents === 1 ? "" : "s"}` })),
      el("div", { class: "mc-title", text: lead.title }),
      el("div", { class: "mc-meta", text: `${lead.source_name} · ${ago(row.last.newest.published)}` }),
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
    // Touch has no hover: the first tap shows the card, a second tap on the same place filters.
    let pointer = "mouse";
    g.addEventListener("pointerdown", (e) => { pointer = e.pointerType; });
    g.addEventListener("click", () => {
      if (pointer === "touch" && card.dataset.for !== name) { showCard(name, row, cx, cy, true); return; }
      hideCard();
      selectPlace(state.place === name ? null : name);
    });
    g.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); selectPlace(state.place === name ? null : name); } });
    g.addEventListener("pointerenter", (e) => { if (e.pointerType !== "touch") showCard(name, row, cx, cy, false); });
    g.addEventListener("pointerleave", (e) => { if (e.pointerType !== "touch") hideCard(); });
    // Keyboard focus only: a tap also focuses the place, and must not count as the first tap.
    g.addEventListener("focus", () => { if (g.matches(":focus-visible")) showCard(name, row, cx, cy, false); });
    g.addEventListener("blur", hideCard);
    const size = 3 + Math.min(6, Math.sqrt(row.stories) * 2);
    // Fades with the age of its latest story: full in the last 24 hours, down to 40 % at the start of the period.
    const age = Math.max(0, (Date.now() - row.newest) / 86400e3 - 1) / Math.max(1, state.days - 1);
    g.style.opacity = (1 - 0.6 * Math.min(1, age)).toFixed(2);
    // A new incident brought by a live update: one ripple, once.
    if (ARRIVED.has(name)) g.append(svg("circle", { cx, cy, r: size + 2, class: "arrive" }));
    if (row.fresh) {
      const ping = svg("circle", { cx, cy, r: size + 2, class: "ping" + (row.incidents ? " inc" : "") });
      ping.style.animationDelay = `${(pings++ % 5) * 0.7}s`;
      g.append(ping);
    }
    if (row.incidents) g.append(svg("circle", { cx, cy, r: size + 2, class: "ring" }));
    g.append(svg("circle", { cx, cy, r: size, class: "city" + (row.incidents ? " inc" : "") }));
    labels.push({ g, name, cx, cy, size, stories: row.stories });
    root.append(g);
  }
  placeLabels(labels, W, H);
  ARRIVED.clear();
  for (const [name, row] of ranked.slice(0, 10)) {
    const btn = el("button", { type: "button", class: "place-btn" + (state.place === name ? " active" : ""), "aria-pressed": String(state.place === name), "data-place": name },
      el("span", { text: name }), el("b", { text: String(row.stories) }));
    btn.addEventListener("click", () => selectPlace(state.place === name ? null : name));
    list.append(el("li", { class: row.incidents ? "inc" : "" }, btn));
  }
  if (!ranked.length) list.append(el("li", {}, el("span", { text: "No place named yet" })));
  box.replaceChildren(root, card);
  box.onkeydown = (e) => { if (e.key === "Escape") hideCard(); };
  box.onclick = (e) => { if (!e.target.closest(".city-g")) hideCard(); };
}

/* ---------------------------------------------------------------- ticker and sparklines */

function renderTicker() {
  const track = $("ticker");
  track.replaceChildren();
  const recent = clusters(ITEMS.filter((i) => i.swiss && i.category !== "other"))
    .sort((a, b) => b.newest.published.localeCompare(a.newest.published)).slice(0, 12);
  // Unchanged after a live update: left running, so the scrolling text does not jump back to the start.
  const sig = recent.map((c) => c.latest.link + c.latest.title).join("|");
  if (track.dataset.sig === sig) return;
  track.dataset.sig = sig;
  const cls = { incident: "", law: "", advisory: "adv", policy: "pol" };
  for (const c of recent) {
    const href = safeHref(c.latest.link);
    const node = href ? el("a", { href, rel: "noopener noreferrer", class: cls[c.latest.category] || "" })
                      : el("span", { class: cls[c.latest.category] || "" });
    node.append(el("b", { text: (TAG_LABEL[c.latest.category] || "").toUpperCase() }), c.latest.title);
    track.append(node);
  }
  track.style.animationDuration = `${Math.max(40, recent.length * 9)}s`;
}

function spark(id, values, color) {
  const box = $(id);
  if (!box) return;
  box.replaceChildren();
  if (values.length < 7 || values.every((v) => !v)) return;  // too short to mean anything
  const W = 200, H = 28, max = Math.max(...values, 1);
  const pts = values.map((v, i) => [(i / Math.max(1, values.length - 1)) * W, H - (v / max) * (H - 3) - 1.5]);
  const d = pts.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join("");
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: "none" });
  root.append(svg("path", { d: `${d}L${W},${H}L0,${H}Z`, class: "area", fill: color }));
  root.append(svg("path", { d, class: "line", stroke: color, "vector-effect": "non-scaling-stroke" }));
  box.append(root);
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

// Stories counted on the day they began, only those that began in the period: the incidents line then
// adds up to the incidents figure (follow-ups of earlier incidents are not new incidents).
function dailyCounts(keep, pick) {
  const start = coverageStart(), now = Date.now();
  // Only days fully covered by the collection: a sparkline must not show the start-up as a trend.
  const covered = start === null ? state.days : Math.min(state.days, Math.floor((now - start) / 86400e3));
  const days = Math.max(0, covered), out = new Array(days).fill(0);
  const starts = storyStarts(keep);
  for (const c of clusters(inPeriod(ITEMS).filter(keep))) {
    if (!pick(c)) continue;
    const idx = days - 1 - Math.floor((now - starts.get(c.items[0].cluster)) / 86400e3);
    if (idx >= 0 && idx < days) out[idx]++;
  }
  return out;
}

function renderSparks(period) {
  const swiss = (i) => i.swiss;
  spark("s-stories", dailyCounts(swiss, () => true), C.blue);
  spark("s-incidents", dailyCounts(swiss, (c) => c.latest.category === "incident"), C.crit);
  spark("s-official", dailyCounts((i) => i.kind === "official", () => true), C.blue);
  if (STATS.ransomware) spark("s-rw", STATS.ransomware.weekly.map((w) => w.count), C.warn);
}

/* ---------------------------------------------------------------- render */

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
  $("p-sources").textContent = `${ok}/${total} up`;
  $("p-updated").textContent = updatedLabel(META.generated);
  $("p-next").textContent = nextLabel(nextUpdate(META.generated));
}

function boot() {
  const typed = $("typed"), id = $("idblock"), bar = $("statusbar");
  // The title shows at once; only the command line types, quickly. The status pills follow it.
  id.classList.add("show");
  const done = () => setTimeout(() => bar.classList.add("boot"), 120);
  // Typed once per visit: a reload or a return from the About page shows everything at once.
  let seen = false;
  try { seen = sessionStorage.getItem("scw-booted") === "1"; sessionStorage.setItem("scw-booted", "1"); } catch (e) { /* storage blocked */ }
  if (REDUCED || seen) { bar.classList.add("boot"); return; }
  const text = typed.textContent;
  typed.textContent = "";
  let i = 0;
  const tick = () => {
    typed.textContent = text.slice(0, ++i);
    if (i < text.length) setTimeout(tick, 10 + Math.random() * 14);
    else done();
  };
  setTimeout(tick, 80);
}

function renderKpis(period) {
  const F = figures();
  if (F) {
    countUp($("k-stories"), F.stories);
    countUp($("k-incidents"), F.incidents);
    countUp($("k-official"), F.official);
  } else {
    const swissClusters = clusters(period.filter((i) => i.swiss));
    countUp($("k-stories"), swissClusters.length);
    countUp($("k-incidents"), swissClusters.filter((c) => c.latest.category === "incident").length);
    countUp($("k-official"), clusters(period.filter((i) => i.kind === "official")).length);
  }

  const rw = STATS.ransomware;
  if (rw) {
    countUp($("k-rw30"), rw.last30);
    const top = rw.top_group_30d;
    // Factual context only: say so when one group posted a large share of the month's claims.
    $("k-rw30-sub").textContent = top && rw.last30 >= 6 && top.count * 3 >= rw.last30
      ? `${top.count} of them by ${top.name}` : "posted on leak sites";
    // The year-to-date count shares the card: one ransomware figure, with the year as context.
    $("k-rwytd").textContent = `${rw.ytd} in ${rw.year || new Date().getFullYear()}`;
  } else {
    $("k-rw30").textContent = "–"; $("k-rwytd").textContent = "";
    $("k-rw30-sub").textContent = "no data yet";
  }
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
  const rest = [where, s > 1 ? `${s} sources` : c.latest.source_name, ago(c.newest.published)].filter(Boolean).join(" · ");
  // The organisation hit, as written in a headline of the story (collector: ai_target), in bold first:
  // who was hit, readable whatever the headline's language.
  const org = [c.latest, ...c.items].map((i) => i.ai_target).find(Boolean);
  const row = el("details", { class: "inc-row" + (recent ? " recent" : "") + (since ? " update" : "") },
    el("summary", {},
      el("span", { class: "dot", "aria-hidden": "true" }),
      // The fact only (first reported on an earlier day), not a claim that the new article brings news.
      el("span", { class: "t" }, since ? el("span", { class: "upd", text: `since ${since}` }) : null, link(c.latest.link, c.latest.title)),
      el("span", { class: "m" }, org ? el("strong", { class: "org", text: org }) : null, org ? ` ${rest}` : rest)));
  const ul = el("ul");
  for (const item of ordered) {
    ul.append(el("li", {}, link(item.link, item.title), " ",
      el("span", { class: "info", text: `· ${item.source_name} · ${ago(item.published)}` })));
  }
  // Said openly when the AI model joined articles the keyword grouping had kept apart.
  if (c.items.some((i) => i.ai_group && c.items.some((o) => o.id === i.ai_group))) {
    ul.append(el("li", { class: "info", text: "grouped by the AI model, from the titles" }));
  }
  row.append(ul);
  return row;
}

function renderIncidents(period) {
  const box = $("incidents");
  // Same definition as the "incidents" key figure: Swiss-related stories whose headline reports an
  // incident. All of them, the most recently reported first, so the list and the figure always agree.
  const F = figures(), byId = swissStories(period);
  const list = F ? F.incident_stories.map((id) => byId.get(id)).filter(Boolean)
    : [...byId.values()].filter((c) => c.latest.category === "incident")
        .sort((a, b) => b.newest.published.localeCompare(a.newest.published) || b.sources.size - a.sources.size);
  box.replaceChildren();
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
    while (rows.length > first && panel.offsetHeight > room) {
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
  const nice = step * 4;
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H });
  for (let i = 0; i <= 4; i++) {
    const y = padT + (H - padT - padB) * (1 - i / 4);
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
  const slot = (W - padL) / series.length, bw = Math.max(1, slot * 0.72);
  if (opts.partial) {
    // Days before collection started: shaded and labelled, so nobody reads them as a trend.
    // A shaded zone (no frame, which read as the chart's border) and a marker where collection starts.
    const pw = opts.partial * slot;
    root.append(svg("rect", { x: padL, y: padT, width: pw, height: H - padT - padB, class: "partial" }));
    if (opts.partial < series.length) {
      root.append(svg("line", { x1: padL + pw, x2: padL + pw, y1: padT, y2: H - padB, class: "partial-edge" }));
    }
    if (pw > 90) {
      const t = svg("text", { x: padL + pw - 6, y: padT + 14, "text-anchor": "end", class: "partial-label" });
      t.textContent = "incomplete · collection starts here →";
      root.append(t);
    }
  }
  // No more date labels than the width can hold (about 56 px each), so they never overlap on a phone.
  const fit = Math.max(2, Math.floor((W - padL) / 56));
  const every = Math.ceil(series.length / Math.min(opts.labels || 8, fit));
  series.forEach((s, idx) => {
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
    }
    if (idx % every === 0) {
      const t = svg("text", { x: x + bw / 2, y: H - 4, "text-anchor": "middle", class: "axis" });
      t.textContent = s.short || s.label;
      root.append(t);
    }
  });
  overlay.forEach((n) => root.append(n));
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

/* CISA KEV: vulnerabilities added to the catalogue in the period, newest first. Worldwide, not Swiss. */
const KEV_FIRST = 4;
function renderKev() {
  const list = $("kev"), sum = $("kev-sum"), more = $("kev-more");
  const since = new Date(dataTime() - state.days * 86400e3).toISOString().slice(0, 10);
  const rows = ((KEV && KEV.items) || []).filter((k) => k.added > since);
  const F = figures(), counts = (F && F.kev) || { added: rows.length, ransomware: rows.filter((k) => k.ransomware).length };
  list.replaceChildren();
  if (!KEV) { sum.textContent = ""; list.append(el("li", { class: "empty", text: "No data yet." })); more.hidden = true; return; }
  sum.textContent = `${counts.added} ${counts.added === 1 ? "vulnerability" : "vulnerabilities"} added in the last ${state.days} days`
    + (counts.ransomware ? `, ${counts.ransomware} used in ransomware campaigns.` : ".");
  if (!rows.length) list.append(el("li", { class: "empty", text: "none in this period" }));
  for (const k of state.kevOpen ? rows : rows.slice(0, KEV_FIRST)) {
    list.append(el("li", {},
      el("div", { class: "kev-top" }, el("b", { text: (k.product && k.product !== k.vendor ? [k.vendor, k.product] : [k.vendor || k.product]).join(" · ") }),
        k.ransomware ? el("span", { class: "kev-rw", text: "ransomware" }) : null),
      el("div", { class: "kev-name", text: k.name }),
      el("div", { class: "info" }, link(`https://nvd.nist.gov/vuln/detail/${k.cve}`, k.cve), ` · added ${shortDate(k.added)}`)));
  }
  more.hidden = rows.length <= KEV_FIRST;
  more.textContent = state.kevOpen ? "show less" : `show ${rows.length - KEV_FIRST} more`;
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
      key, label: shortDate(key), short: shortDate(key),
      pickLabel: (row ? `${shortDate(key)}: ${row.rank ? `rank ${row.rank}` : "not in the top 100"} · ${share.toFixed(2)} %`
                      + (unusual(share) ? " · unusual" : "") : `${shortDate(key)}: no data`) + " · click to see the news around this day",
      values: [{ key: "share", value: share, color: unusual(share) ? C.crit : C.blue,
        tip: row ? `${shortDate(key)}: ${row.rank ? `rank ${row.rank}` : "not in the top 100"} · ${share.toFixed(2)} % of mitigated web attacks`
                   + (unusual(share) ? ` · unusual (over twice the typical ${typical.toFixed(2)} %)` : "")
                 : `${shortDate(key)}: no data` }],
    });
  }
  barChart(box, series, { height: 190, labels: state.days === 7 ? 7 : 10, unit: " %", padL: 40,
    baseline: { value: typical, label: `typical level: ${typical.toFixed(2)} % (90-day median)` },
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
  let text = rank ? `Usually the ${ordinal(rank)} most targeted country over the last ${state.days} days`
                  : `Outside the top 100 targeted countries over the last ${state.days} days`;
  text += ` (${avg(now).toFixed(2)} % of mitigated web attacks worldwide`;
  if (before.length >= state.days * 0.8) text += `; previous ${state.days} days: ${rankBefore ? `${ordinal(rankBefore)}, ` : ""}${avg(before).toFixed(2)} %`;
  text += "). ";
  text += odd ? `${odd} unusual ${odd > 1 ? "days" : "day"} in red.` : "No unusual day.";
  sum.textContent = text;
}

function renderDaily(period) {
  // Swiss-related stories that began in the period, on the day of their first article (as the figures).
  const byDay = new Map();
  const starts = storyStarts((i) => i.swiss);
  const since = dataTime() - state.days * 86400e3;
  for (const c of clusters(period.filter((i) => i.swiss))) {
    const begun = starts.get(c.items[0].cluster);
    if (begun < since) continue;  // a continuing story: counted on the day it began, before the period
    const day = new Date(begun).toISOString().slice(0, 10);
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
  const startDay = start === null ? "" : new Date(start).toISOString().slice(0, 10);
  const series = [];
  let partial = 0;
  for (let end = 0; end < state.days; end += span) {  // offsets in days back from today, newest block first
    const first = Math.min(state.days - 1, end + span - 1);  // the oldest block may be shorter
    const days = [];
    for (let i = first; i >= end; i--) days.push(new Date(Date.now() - i * 86400e3).toISOString().slice(0, 10));
    const row = { incident: 0, other: 0 };
    for (const key of days) { const r = byDay.get(key); if (r) { row.incident += r.incident; row.other += r.other; } }
    const from = days[0], to = days[days.length - 1];
    // Shaded part: whole blocks before the collection start, plus the share of the block it starts in.
    partial += days.filter((k) => k < startDay).length / days.length;
    series.unshift({
      key: to,
      label: weekly ? `${shortDate(from)} – ${shortDate(to)}` : shortDate(to),
      short: shortDate(weekly ? from : to),
      values: [
        { key: "other stories", value: row.other, color: C.blue },
        { key: "incidents", value: row.incident, color: C.crit },
      ],
    });
  }
  barChart($("daily-chart"), series, { height: 190, labels: state.days === 7 ? 7 : weekly ? 7 : 10, partial });
}

function renderRansomware() {
  const rw = STATS.ransomware;
  const chart = $("rw-chart");
  if (!rw) { chart.replaceChildren(el("p", { class: "empty", text: "No data yet." })); return; }
  barChart(chart, rw.weekly.map((w) => ({
    label: `Week of ${shortDate(w.week)}`, short: shortDate(w.week),
    values: [{ key: "claims", value: w.count, color: C.warn }],
  })), { height: 150, labels: 7 });

  // link(name): the group's profile on ransomware.live (background, techniques, exploited flaws).
  const fill = (id, rows, link) => {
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
  fill("rw-sectors", rw.top_sectors_90d || []);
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
  const counts = { all: all.length };
  for (const c of all) counts[c.latest.category] = (counts[c.latest.category] || 0) + 1;

  const chips = $("chips");
  chips.replaceChildren();
  for (const [key, label] of CATS) {
    const b = el("button", { type: "button", class: "chip" + (state.cat === key ? " active" : ""), "aria-pressed": String(state.cat === key) },
      label, el("b", { text: String(counts[key] || 0) }));
    b.addEventListener("click", () => { state.cat = key; state.shown = PAGE; renderFeed(inPeriod(ITEMS)); });
    chips.append(b);
  }

  const list = all.filter((c) => state.cat === "all" || c.latest.category === state.cat);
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
  if (!list.length) feed.append(el("li", {}, el("span"), el("p", { class: "empty", text: "nothing matches these filters" })));
  for (const c of list.slice(0, state.shown)) {
    const item = c.latest;
    const others = [...c.sources].filter((s) => s !== item.source_name);
    const seen = FEED_SEEN.has(item.link);
    FEED_SEEN.add(item.link);
    feed.append(el("li", seen ? { class: "old" } : {},
      el("span", { class: `cat ${item.category}`, text: TAG_LABEL[item.category] || item.category }),
      el("div", {},
        el("div", { class: "title" }, link(item.link, item.title)),
        el("div", { class: "info" },
          el("span", { class: "lang", text: (item.lang || "").toUpperCase() }),
          el("span", { text: item.source_name }),
          el("span", { text: ago(c.newest.published) }),
          others.length ? el("span", { text: `also: ${others.join(", ")}` }) : null))));
  }
  const more = $("more");
  more.hidden = list.length <= state.shown;
}

function renderSources() {
  const body = $("sources");
  body.replaceChildren();
  const select = $("f-source");
  // Items kept over the last 30 days, per source: what each source actually brings.
  const since = Date.now() - 30 * 86400e3, kept30 = {};
  for (const i of ITEMS) if (Date.parse(i.published) >= since) kept30[i.source] = (kept30[i.source] || 0) + 1;
  for (const s of META.sources || []) {
    const status = s.ok ? el("span", { class: "ok", text: "working" }) : el("span", { class: "err", text: s.error === "disabled" ? "disabled" : "unreachable" });
    const name = s.url && s.kind !== "ransomware" ? link(s.url, s.name) : el("span", { text: s.name });
    body.append(el("tr", {}, el("td", {}, name), el("td", { text: s.kind }), el("td", {}, status),
      el("td", { text: s.kind === "ransomware" ? "counts only" : s.kind === "radar" ? "shares only" : s.kind === "kev" ? "catalogue" : String(kept30[s.id] || 0) })));
    if (s.kind !== "ransomware" && !select.querySelector(`option[value="${CSS.escape(s.id)}"]`)) {
      select.append(el("option", { value: s.id, text: s.name }));
    }
  }
}

function render() {
  if (RENDERED) settle();
  const period = inPeriod(ITEMS);
  document.querySelectorAll(".periods button").forEach((b) => b.classList.toggle("active", Number(b.dataset.days) === state.days));
  const partial = partialPeriod();
  document.querySelectorAll("[data-win]").forEach((n) => { n.textContent = `${state.days}d${partial ? "*" : ""}`; });
  const note = $("coverage-note");
  if (partial) {
    note.hidden = false;
    note.textContent = `* Collection started on ${new Date(coverageStart()).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" })}. ` +
      "Earlier days only include what the feeds still listed, so counts and trends before that date are incomplete.";
  } else note.hidden = true;
  renderKpis(period);
  renderSparks(period);
  renderMap(period);
  renderIncidents(period);
  renderRadar();
  renderKev();
  renderDaily(period);
  renderFeed(period);
  RENDERED = true;
}

/* ---------------------------------------------------------------- init */

function bind() {
  document.querySelectorAll(".periods button").forEach((b) =>
    b.addEventListener("click", () => { state.days = Number(b.dataset.days); state.shown = PAGE; render(); }));
  $("f-swiss").addEventListener("change", (e) => { state.swiss = e.target.checked; state.shown = PAGE; renderFeed(inPeriod(ITEMS)); });
  $("f-source").addEventListener("change", (e) => { state.source = e.target.value; state.shown = PAGE; renderFeed(inPeriod(ITEMS)); });
  let timer;
  $("f-search").addEventListener("input", (e) => {
    clearTimeout(timer);
    timer = setTimeout(() => { state.q = e.target.value; state.shown = PAGE; renderFeed(inPeriod(ITEMS)); }, 150);
  });
  $("inc-more").addEventListener("click", () => { state.incOpen = !state.incOpen; renderIncidents(inPeriod(ITEMS)); });
  $("kev-more").addEventListener("click", () => { state.kevOpen = !state.kevOpen; renderKev(); });
  $("more").addEventListener("click", () => { state.shown += PAGE; renderFeed(inPeriod(ITEMS)); });
  // Each key figure leads to its panel (on a phone, the panels are far below the figures). "official"
  // opens the feed on the federal publications.
  document.querySelectorAll(".kpi[data-go]").forEach((card) => {
    card.setAttribute("role", "link");
    card.tabIndex = 0;
    const go = () => {
      if (card.dataset.source) {
        state.source = card.dataset.source; state.cat = "all"; state.shown = PAGE;
        $("f-source").value = state.source;
        renderFeed(inPeriod(ITEMS));
      }
      $(card.dataset.go).closest("section").scrollIntoView({ behavior: REDUCED ? "auto" : "smooth", block: "start" });
    };
    card.addEventListener("click", go);
    card.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go(); } });
  });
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
  const [items, stats, radar, kev] = await Promise.all([
    getJSON("data/items.json", null), getJSON("data/stats.json", null), getJSON("data/radar.json", RADAR), getJSON("data/kev.json", KEV),
  ]);
  if (!Array.isArray(items) || !stats) return;  // keep what is shown; the next check tries again
  const before = incidentStories();
  ITEMS = items; STATS = stats; META = meta; RADAR = radar; KEV = kev;
  addExtraPlaces();
  for (const c of clusters(ITEMS.filter((i) => i.swiss))) {
    if (c.latest.category === "incident" && !before.has(c.items[0].cluster)) storyPlaces(c).forEach((n) => ARRIVED.add(n));
  }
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
      if (pendingMeta && window.scrollY < 200) applyUpdate();
    }, { passive: true });
  }
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) applyUpdate();
    else checkForUpdate();
  });
  setInterval(() => (pendingMeta ? applyUpdate() : checkForUpdate()), CHECK_MS);
  // An update waiting for a quiet moment: retried as soon as the page has been left alone long enough.
  setInterval(() => { if (pendingMeta) applyUpdate(); }, IDLE_MS / 2);
}

async function init() {
  bind();
  boot();
  let placesData;
  [ITEMS, STATS, META, placesData, RADAR, KEV] = await Promise.all([
    getJSON("data/items.json", []), getJSON("data/stats.json", {}), getJSON("data/meta.json", {}), getJSON("data/places.json", {}),
    getJSON("data/radar.json", null), getJSON("data/kev.json", null),
  ]);
  setPlaces(placesData);
  state.place = placeFromHash();
  window.addEventListener("hashchange", () => selectPlace(placeFromHash(), true));
  if (!Array.isArray(ITEMS)) ITEMS = [];
  renderStatus();
  renderSources();
  renderRansomware();
  renderTicker();
  render();
  if (state.place) $("h-feed").scrollIntoView({ block: "start" });
  setInterval(renderStatus, 60e3);
  watchForUpdates();
  // The incident list is fitted to the map's height: measured again once the web fonts are in.
  if (document.fonts) document.fonts.ready.then(() => renderIncidents(inPeriod(ITEMS)));
  // Redraw charts only when the width really changes (mobile browsers fire resize while scrolling).
  let resize, lastWidth = window.innerWidth;
  window.addEventListener("resize", () => {
    clearTimeout(resize);
    resize = setTimeout(() => {
      if (window.innerWidth === lastWidth) return;
      lastWidth = window.innerWidth;
      settle();
      renderRansomware(); renderRadar(); renderKev(); renderDaily(inPeriod(ITEMS)); renderIncidents(inPeriod(ITEMS));
    }, 200);
  });
}

document.addEventListener("DOMContentLoaded", init);
