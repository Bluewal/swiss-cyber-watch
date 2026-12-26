/* Swiss Cyber Watch: the map of Switzerland (places, the lit grid, the radar sweep, period switches and the place card). */
"use strict";

// Rough outline of Switzerland (lon, lat), enough for a dot-matrix map.
let CH_OUTLINE = [];

// Places on the map (name, position). Which stories are in which place is decided by the collector; organisations count at their
// head office (Bedag -> Bern, Abacus -> St. Gallen...), which the page says in its legend.
let PLACES = [], BASE_PLACES = [];

const fold = (t) => t.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
function setPlaces(data) {
  CH_OUTLINE = (data && data.outline) || [];
  BASE_PLACES = ((data && data.places) || []).map((p) => [p.name, p.lon, p.lat]);
  PLACE_WORDS = new Map(((data && data.places) || []).map((p) => [p.name, p.words.map((w) => w.replace("*", "")).join(" ")]));  // for the search (find.js)
  addExtraPlaces();
}
let PLACE_WORDS = new Map();
// Plus the municipalities that only the AI model's answers name (collector: stats.extra_places).
function addExtraPlaces() {
  const known = new Set(BASE_PLACES.map((p) => p[0]));
  PLACES = BASE_PLACES.concat(((STATS && STATS.extra_places) || [])
    .filter((p) => p && !known.has(p.name)).map((p) => [p.name, p.lon, p.lat]));
}

// The places a story is in: for an incident, the register's one place, written on each of its articles by the collector
// (register.settle_stories); the page never matches titles itself.
const storyPlaces = (c) => new Set(c.items.flatMap((i) => i.places || []));

// The map: incident stories only, by place, with the organisations hit there (newest first).
function incidentPlaces(period) {
  const inc = incidentSet(), counts = new Map(), F = figures();
  // While searching, the incidents found, whatever the period (find.js).
  for (const c of FIND ? FOUND : clusters(period.filter((i) => inc.has(i.cluster)))) {
    const org = storyOrg(c);  // as in the incident log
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
  renderFeed(ITEMS);
  if (state.day) $("h-feed").scrollIntoView({ behavior: REDUCED ? "auto" : "smooth", block: "start" });
}

// A day of the chart: most are older than the collection, with no article kept. Said, rather than an empty feed.
function pickDay(day) {
  if (ITEMS.some((i) => (!state.swiss || i.swiss) && nearDay(i.published, day))) selectDay(day);
  else toast(`no article kept around ${shortDate(day)}${coverageStart() ? `: the collection started on ${shortDate(localDay(coverageStart()))}` : ""}`);
}

function selectPlace(name, scroll = true) {
  state.place = name || null;
  state.shown = PAGE;
  try {
    if (!FIND) history.replaceState(null, "", state.place ? `#place-${placeSlug(state.place)}` : location.pathname);
  } catch (e) { /* sandboxed frames */ }
  // Update highlights in place: re-drawing the map would replay its entrance animation.
  document.querySelectorAll("[data-place]").forEach((n) => {
    const on = n.dataset.place === state.place;
    n.classList.toggle("active", on);
    if (n.tagName === "BUTTON") n.setAttribute("aria-pressed", String(on));
  });
  // The incident log beside the map shows that place's incidents; the feed below, all its stories.
  renderIncidents(inPeriod(ITEMS));
  renderFeed(ITEMS);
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
const storyOrg = (c) => [c.latest, ...c.items].map((i) => i.org || i.ai_target).find(Boolean);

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
  if (FIND) closeFind();
  if (!item) { location.replace(`/register/incident-${id8}`); return; }  // articles leave after 120 days, the register keeps them
  // The period that holds the day it was first reported, where its line is; failing that, its last article.
  const newest = Math.max(...ITEMS.filter((i) => i.cluster === item.cluster).map((i) => Date.parse(i.published)));
  const began = Date.parse((((STATS.periods || {})["90"] || {}).incident_started || {})[item.cluster]);
  const age = (dataTime() - (dataTime() - began < 90 * 86400e3 ? began : newest)) / 86400e3;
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
  document.querySelectorAll(".inc-row, .inc-still").forEach((r) => r.classList.toggle("hot", !!name && (r.dataset.places || "").split("|").includes(name)));
}
document.addEventListener("pointerover", (e) => {
  if (e.pointerType === "touch") return;
  const row = e.target.closest && e.target.closest(".inc-row, .inc-still");
  if (row === hotPlaces.row) return;
  hotPlaces.row = row;
  hotPlaces(row && row.dataset.places ? row.dataset.places.split("|") : null);
});

/* The map's own units, and the time the radar needle takes for one turn. */
const MAP_W = 640, MAP_H = 400, MAP_X = MAP_W / 2, MAP_Y = MAP_H / 2, TURN = 1300;

/* Longitude (already times k) and latitude to map units. */
function mapScale(k) {
  const x0 = 5.9 * k, x1 = 10.55 * k, y0 = 47.86, y1 = 45.76;
  return {
    sx: (x) => ((x - x0) / (x1 - x0)) * MAP_W,
    sy: (y) => ((y0 - y) / (y0 - y1)) * MAP_H,
    r: Math.min(MAP_W / ((x1 - x0) / 0.05), MAP_H / ((y0 - y1) / 0.05)) * 0.36,
  };
}

/* The grid, in a layer of its own under the places: revealed by one mask on the first sweep (style.css). */
function makeGrid(dots, { sx, sy, r }) {
  const layer = svg("svg", { viewBox: `0 0 ${MAP_W} ${MAP_H}`, class: "map-grid", "aria-hidden": "true" });
  return { layer, cells: dots.map(([x, y]) => {
    const c = svg("circle", { cx: sx(x).toFixed(1), cy: sy(y).toFixed(1), r: r.toFixed(2), class: "px" });
    layer.append(c);
    return { c, x: sx(x), y: sy(y) };
  }) };
}

/* A period switch: a copy of the grid as it was, faded out over the new glow (style.css, .map-grid-old). */
function fadingGrid() {
  const old = GRID.layer.cloneNode(true);
  old.setAttribute("class", "map-grid-old");
  old.addEventListener("animationend", () => old.remove());
  return old;
}

/* The grid lights up around each place hit, like an LED panel: strongest at the place, fading with the
   distance and with the age of its latest incident (style.css, .map .px.lit). Computed once per drawing. */
function lightGrid(hit) {
  for (const d of GRID.cells) {
    let lit = 0;
    for (const p of hit) {
      const dist = Math.hypot(d.x - p.x, d.y - p.y);
      if (dist < p.reach) lit = Math.max(lit, (1 - dist / p.reach) ** 1.6 * p.heat);
    }
    if (lit > 0.03) { d.c.classList.add("lit"); d.c.style.setProperty("--lit", lit.toFixed(2)); }
  }
}

/* Once per visit, when the map first comes into view: a radar needle turns once around the middle of the
   country, as in the logo, and the grid appears behind it. Not on a phone scrolled past, not twice, not
   with reduced motion. The same dots and animation as before, plus one turning shape: no cost. */
function drawSweep(root, box) {
  box.classList.add("sweep-wait");
  // The needle and its fading trail: a 50° wedge, bright at its leading edge (style.css, .sweep).
  const R = Math.hypot(MAP_W, MAP_H) / 2 + 10, wedge = (deg) => {
    const a = (deg * Math.PI) / 180;
    return `M${MAP_X},${MAP_Y} L${MAP_X},${MAP_Y - R} A${R},${R} 0 0 0 ${(MAP_X - R * Math.sin(a)).toFixed(1)},${(MAP_Y - R * Math.cos(a)).toFixed(1)} Z`;
  };
  const g = svg("g", { class: "sweep" });
  g.append(svg("path", { d: wedge(50), class: "sweep-trail" }), svg("path", { d: wedge(12), class: "sweep-trail" }),
    svg("line", { x1: MAP_X, y1: MAP_Y, x2: MAP_X, y2: MAP_Y - R, class: "sweep-needle" }));
  // Range rings around the centre, as on the logo: shown with the needle, gone with it.
  const rings = svg("g", { class: "sweep sweep-rings" });
  for (const k of [0.3, 0.6, 0.9]) rings.append(svg("circle", { cx: MAP_X, cy: MAP_Y, r: (R * k).toFixed(1) }));
  root.append(rings, g);
  if (mapSweep) return;
  mapSweep = new IntersectionObserver((entries) => {
    if (!entries.some((e) => e.isIntersecting)) return;
    mapSweep.disconnect();
    mapSwept = true;
    runSweep(box, TURN, true);
  }, { threshold: 0.35 });
  mapSweep.observe(box);
}

/* When the needle reaches a point, from its start at the top. */
function sweepAt(cx, cy) {
  return `${Math.round((((Math.atan2(cx - MAP_X, MAP_Y - cy) / (2 * Math.PI)) + 1) % 1) * TURN)}ms`;
}

/* The card beside a place: {node, show, hide}. */
function mapCard(box) {
  const node = el("div", { class: "map-card", role: "status", "aria-live": "polite" });
  node.hidden = true;
  const show = (name, row, cx, cy, touch) => {
    const lead = row.last.latest;
    node.replaceChildren(
      el("div", { class: "mc-head" }, el("b", { text: name }),
        row.fresh ? el("span", { class: "mc-new", text: "new · 24 h" })
          : row.again ? el("span", { class: "mc-again", text: "covered again · 24 h" }) : null),
      el("div", { class: "mc-counts" },
        el("span", { class: "crit", text: `${row.incidents} incident${row.incidents === 1 ? "" : "s"}` })),
      row.orgs.length ? el("div", { class: "mc-orgs", text: row.orgs.slice(0, 4).join(" · ") + (row.orgs.length > 4 ? ` · +${row.orgs.length - 4}` : "") }) : null,
      el("div", { class: "mc-title", text: lead.title }),
      el("div", { class: "mc-meta", text: `${outlet(lead)} · ${ago(row.last.newest.published)}`
        + (row.lastBegun && dayKey(row.lastBegun) !== dayKey(row.newest) ? ` · first reported ${new Date(row.lastBegun).toLocaleDateString("en-GB", { day: "numeric", month: "short" })}` : "") }),
      el("div", { class: "mc-hint", text: touch ? "tap again to see its stories" : "click to see its stories" }));
    node.dataset.for = name;
    node.hidden = false;
    // Next to the point, flipped and clamped so the card stays inside the map on any width.
    const bw = box.clientWidth, bh = box.clientHeight, cw = node.offsetWidth, ch = node.offsetHeight, gap = 14;
    const px = (cx / MAP_W) * bw, py = (cy / MAP_H) * bh;
    let left = px + gap, top = py + gap;
    if (left + cw > bw) left = px - gap - cw;
    if (top + ch > bh) top = py - gap - ch;
    node.style.left = `${Math.max(0, Math.min(left, bw - cw))}px`;
    node.style.top = `${Math.max(0, Math.min(top, bh - ch))}px`;
  };
  return { node, show, hide: () => { node.hidden = true; delete node.dataset.for; } };
}

/* Mouse, touch and keyboard on a place. */
function bindPlace(g, name, row, cx, cy, card) {
  const pick = () => selectPlace(state.place === name ? null : name);
  // Touch has no hover: the first tap shows the card, a second tap on the same place filters.
  let pointer = "mouse";
  g.addEventListener("pointerdown", (e) => { pointer = e.pointerType; });
  g.addEventListener("click", () => {
    if (pointer === "touch" && card.node.dataset.for !== name) { card.show(name, row, cx, cy, true); return; }
    card.hide();
    pick();
  });
  g.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(); } });
  g.addEventListener("pointerenter", (e) => { if (e.pointerType !== "touch") { card.show(name, row, cx, cy, false); hotRows(name); } });
  g.addEventListener("pointerleave", (e) => { if (e.pointerType !== "touch") { card.hide(); hotRows(null); } });
  // Keyboard focus only: a tap also focuses the place, and must not count as the first tap.
  g.addEventListener("focus", () => { if (g.matches(":focus-visible")) card.show(name, row, cx, cy, false); });
  g.addEventListener("blur", card.hide);
}

/* A place fades with the age of its latest incident: 1 in the last 24 hours, down to 0.35 after two weeks (or at
   the start of a shorter period). Counted in days, not as a share of the period: with incidents only, a share of
   30 or 90 days left every point bright. From the start of the incident, as its pings (incidentPlaces). */
function placeFade(row) {
  if (FIND) return 1;  // a search lights its answer, old or new
  const horizon = Math.min(state.days, 14);
  const age = Math.max(0, (Date.now() - row.started) / 86400e3 - 1) / Math.max(1, horizon - 1);
  return 1 - 0.65 * Math.min(1, age);
}

/* One place: its point, and the animations it takes part in. fx: the layer over the map; pings: those before it. */
function drawPlace(name, row, cx, cy, { sweep, scanning, fx, pings }) {
  const g = svg("g", { class: "city-g" + (state.place === name ? " active" : ""), role: "button", tabindex: "0",
    "aria-label": `${name}: show its stories`, "data-place": name });
  // Swept: the place and its name appear as the needle reaches them, not before (style.css, .sweeping .city-g).
  if (sweep) g.style.setProperty("--at", sweepAt(cx, cy));
  const size = 3 + Math.min(6, Math.sqrt(row.stories) * 2), fade = placeFade(row);
  // Fades by colour, not transparency (style.css, .map .city-g): the grid would show through.
  g.style.setProperty("--fade", `${Math.round(fade * 100)}%`);
  const circle = (cls, delay) => {
    const c = svg("circle", { cx, cy, r: size + 2, class: cls });
    if (delay) c.style.animationDelay = delay;
    return c;
  };
  // A new incident brought by a live update: one ripple, once.
  if (ARRIVED.has(name)) g.append(circle("arrive"));
  // The radar's echo: when the needle passes a place hit, the place answers once (style.css, .blip).
  if (sweep) g.append(circle("blip", sweepAt(cx, cy)));
  if (row.fresh) fx.append(circle("ping" + (row.incidents ? " inc" : ""), `${(pings % 5) * 0.7}s`));
  // A period switch: the place answers as the scan ring (radius 377 x .04 -> .53 in 1 s) reaches it.
  if (scanning) {
    const t = Math.min(1, Math.max(0, (Math.hypot(cx - MAP_X, cy - MAP_Y) / 377 - 0.04) / 0.49));
    const echo = circle("echo", `${Math.round(t * 1000)}ms`);
    echo.addEventListener("animationend", () => echo.remove());
    fx.append(echo);
  }
  if (row.incidents) g.append(circle("ring"));
  g.append(svg("circle", { cx, cy, r: size, class: "city" + (row.incidents ? " inc" : "") }));
  return { g, size, glow: { x: cx, y: cy, reach: 16 + size * 4, heat: ((fade - 0.35) / 0.65) ** 1.5 * 0.85 + 0.15 } };
}

/* The ten places with the most stories, as buttons under the map; beside the log (wide screens), with who was hit there. */
function placeList(counts) {
  const list = $("places");
  list.replaceChildren();
  const ranked = [...counts.entries()].sort((a, b) => b[1].stories - a[1].stories);
  for (const [name, row] of ranked.slice(0, 10)) {
    const btn = el("button", { type: "button", class: "place-btn" + (state.place === name ? " active" : ""), "aria-pressed": String(state.place === name), "data-place": name },
      el("span", { text: name }), el("b", { text: String(row.stories) }), row.orgs.length ? el("span", { class: "who", text: row.orgs.join(", ") }) : null);
    if (row.orgs.length) btn.title = row.orgs.join(", ");
    btn.addEventListener("click", () => selectPlace(state.place === name ? null : name));
    list.append(el("li", { class: row.incidents ? "inc" : "" }, btn));
  }
  const F = figures(), none = F ? !F.incident_stories.length : true;
  if (!ranked.length) list.append(el("li", { class: "no-place", text: !F || !ITEMS.length ? "Data not loaded" : FIND ? (FOUND.length ? "No place known for these incidents" : "Nothing to place") : none ? `No incident to place in the last ${state.days} days` : "No place known for these incidents yet" }));
}

function renderMap(period) {
  const box = $("map");
  const { dots, k } = mapDots();
  const scale = mapScale(k), { sx, sy } = scale;
  const root = svg("svg", { viewBox: `0 0 ${MAP_W} ${MAP_H}`, class: "map-main" });
  const firstGrid = !GRID;
  if (firstGrid) GRID = makeGrid(dots, scale);
  // A period switch: a new scan of the map. The radar sweep: once per visit, never on a period switch.
  const scanning = MAP_SCAN && !REDUCED && mapSwept;
  const sweep = !mapSwept && !REDUCED && "IntersectionObserver" in window;
  MAP_SCAN = false;
  const oldGlow = scanning && !firstGrid ? fadingGrid() : null;
  for (const d of GRID.cells) if (d.c.classList.contains("lit")) { d.c.classList.remove("lit"); d.c.style.removeProperty("--lit"); }
  // The sonar pings, over the map in a layer of their own (style.css, .map-fx).
  const fx = svg("svg", { viewBox: `0 0 ${MAP_W} ${MAP_H}`, class: "map-fx", "aria-hidden": "true" });
  if (scanning) {  // one ring from the centre (style.css, .scan); removed when done
    const ring = svg("circle", { cx: MAP_X, cy: MAP_Y, r: Math.hypot(MAP_W, MAP_H) / 2, class: "scan" });
    ring.addEventListener("animationend", () => ring.remove());
    fx.append(ring);
  }
  if (sweep) drawSweep(root, box);
  else if (firstGrid) GRID.layer.classList.add("grid-in");

  const counts = incidentPlaces(period), card = mapCard(box);
  const glows = [], labels = [];  // where the grid lights up; the names to place
  let pings = 0;
  for (const [name, lon, lat] of PLACES) {
    const row = counts.get(name);
    if (!row) continue;
    const cx = sx(lon * k), cy = sy(lat);
    const { g, size, glow } = drawPlace(name, row, cx, cy, { sweep, scanning, fx, pings });
    if (row.fresh) pings++;
    bindPlace(g, name, row, cx, cy, card);
    glows.push(glow);
    labels.push({ g, name, cx, cy, size, stories: row.stories, newest: row.newest });
    root.append(g);
  }
  // Names stay readable on a phone: about 11 px on screen whatever the map's width (15 map units on a wide one).
  const font = Math.min(26, Math.max(15, Math.round(11 / Math.max(0.1, (box.clientWidth || MAP_W) / MAP_W))));
  root.style.setProperty("--label", `${font}px`);
  placeLabels(labels, MAP_W, MAP_H, font);
  // The legend's far end: where a place's heat bottoms out (14 days, or the start of a shorter period).
  const end = $("heat-end");
  if (end) end.textContent = Math.min(state.days, 14) === 14 ? "2 weeks" : `${Math.min(state.days, 14)} days`;
  lightGrid(glows);
  ARRIVED.clear();
  placeList(counts);
  // Nothing to place: said in the list, and the legend of what is not there goes (style.css, .no-hits).
  box.closest(".map-panel").classList.toggle("no-hits", !counts.size || Boolean(FIND));
  box.replaceChildren(...[GRID.layer, oldGlow, root, fx, card.node].filter(Boolean));
  box.onkeydown = (e) => { if (e.key === "Escape") card.hide(); };
  box.onclick = (e) => { if (!e.target.closest(".city-g")) card.hide(); };
}
