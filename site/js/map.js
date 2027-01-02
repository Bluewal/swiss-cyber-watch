/* Swiss Cyber Watch: the map of Switzerland (places, names and the place card; its light: embers.js). */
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

// The municipality of an incident, as in the register ("Köniz"), which the map may count at a larger town near it.
const townOf = (c) => (c.items.find((i) => i.town) || {}).town || c.items.flatMap((i) => i.places || [])[0];

// The map: incident stories only, by place, with the organisations hit there (newest first).
function incidentPlaces(period) {
  const inc = incidentSet(), counts = new Map(), F = figures(), since = periodStart();
  // While searching, the incidents found, whatever the period (find.js).
  for (const c of FIND ? FOUND : clusters(period.filter((i) => inc.has(i.cluster)))) {
    // When it began (first article), not when it was last covered: the map says where and when it hit; a late repeat by
    // another outlet must not look like a new attack (21.12.2026, Rolex).
    const begun = Date.parse((F && F.incident_started && F.incident_started[c.items[0].cluster])
      || c.items.reduce((a, i) => (i.published < a ? i.published : a), c.items[0].published));
    // New in the period, as the list counts them; an earlier one still in the news is in the list only.
    if (!FIND && begun < since) continue;
    // A day picked above the log (js/incidents.js): the places hit that day, as the log beside it.
    if (!FIND && state.incDay && localDay(begun) !== state.incDay) continue;
    const org = storyOrg(c);  // as in the incident log
    for (const name of storyPlaces(c)) {
      const row = counts.get(name) || { stories: 0, incidents: 0, last: null, orgs: [], started: 0, starts: [], ids: [] };
      row.stories++; row.incidents++;
      row.starts.push(begun);
      row.ids.push(c.items[0].cluster);
      if (begun > row.started) row.started = begun;
      if (!row.started) row.started = Date.parse(c.newest.published);
      const town = townOf(c);
      row.orgs.push({ org, at: c.newest.published, near: town && town !== name ? `${org} (${town})` : org });
      if (!row.last || c.newest.published > row.last.newest.published) { row.last = c; row.lastBegun = begun; }
      counts.set(name, row);
    }
  }
  for (const row of counts.values()) {
    row.newest = Date.parse(row.last.newest.published);
    row.fresh = Date.now() - row.started < 86400e3;            // a new incident: pings, "new · 24 h"
    row.again = !row.fresh && Date.now() - row.newest < 86400e3;  // an older one covered again today
    row.orgs = row.orgs.filter((o) => o.org).sort((a, b) => b.at.localeCompare(a.at));
    row.who = [...new Set(row.orgs.map((o) => o.near))];  // on the point's card, with the municipality when it is not the point's
    row.orgs = [...new Set(row.orgs.map((o) => o.org))];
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
  askLight();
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
/* What the press says of the attack (collector/attacks.py), in the words of the OFCS's statistics: [] when it says nothing. */
const ATTACKS = { ransomware: "ransomware", ddos: "DDoS", malware: "malware", credentials: "credential theft", leak: "data leak", hacking: "hacking", other: "other type" };
const typeOf = (c) => { const key = (c.items.find((i) => i.attack) || {}).attack; return Object.hasOwn(ATTACKS, key || "") ? ATTACKS[key] : null; };
const viaSupplier = (c) => c.items.some((i) => i.route === "supplier");
const attackOf = (c) => [typeOf(c), viaSupplier(c) ? "via a supplier" : null].filter(Boolean);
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
  const day = began >= periodStart(90) ? began : newest;
  if (day < periodStart()) {
    const days = [7, 30, 90].find((d) => day >= periodStart(d));
    if (!days) { toast("this incident is older than 90 days, the longest period shown"); return; }
    state.days = days;
  }
  state.place = null; state.incDay = null;
  state.target = id8;
  state.targetAt = Date.now();
  render();
  let row = document.querySelector(`.inc-row[data-ids~="${id8}"]`);
  if (!row) { state.incOpen = true; renderIncidents(inPeriod(ITEMS)); row = document.querySelector(`.inc-row[data-ids~="${id8}"]`); }
  if (!row) { toast("this story is not listed as a Swiss incident any more"); state.target = null; return; }
  // A short story is centred; a long one (many articles) starts at its title, below the top bar.
  if (scroll) row.scrollIntoView({ behavior: REDUCED ? "auto" : "smooth", block: row.offsetHeight > innerHeight * 0.55 ? "start" : "center" });
  // Its places answer on the map, as for a new incident.
  const places = new Set(ITEMS.filter((i) => i.cluster === item.cluster).flatMap((i) => i.places || []));
  strike(places);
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
  for (let lat = 47.84; lat >= 45.78; lat -= step) for (let x = 5.9 * k; x <= 10.55 * k; x += step) if (inside(x, lat, poly)) dots.push([x, lat]);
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

function onScreen(node) {
  const r = node.getBoundingClientRect();
  return r.bottom > 0 && r.top < (window.innerHeight || document.documentElement.clientHeight);
}

// The incident log and the map answer each other on hover (a mouse only; on touch, a tap filters): an
// incident lights its places, a place lights its incidents.
function hotPlaces(names) {
  // The other places step back, as the other days do on a chart (embers.js; their names: style.css, .far).
  const hot = names && names.filter((n) => LIGHT.hits.some((p) => p.name === n));
  LIGHT.hot = hot && hot.length ? hot : null;
  for (const p of LIGHT.hits) {
    p.g.classList.toggle("hot", !!LIGHT.hot && hot.includes(p.name));
    p.g.classList.toggle("far", !!LIGHT.hot && !hot.includes(p.name));
  }
  askLight();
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

/* The map's own units. */
const MAP_W = 640, MAP_H = 400;

/* Longitude (already times k) and latitude to map units. */
function mapScale(k) {
  const x0 = 5.9 * k, x1 = 10.55 * k, y0 = 47.86, y1 = 45.76;
  return {
    sx: (x) => ((x - x0) / (x1 - x0)) * MAP_W,
    sy: (y) => ((y0 - y) / (y0 - y1)) * MAP_H,
    r: Math.min(MAP_W / ((x1 - x0) / 0.05), MAP_H / ((y0 - y1) / 0.05)) * 0.36,
  };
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
      row.who.length ? el("div", { class: "mc-orgs", text: row.who.slice(0, 4).join(" · ") + (row.who.length > 4 ? ` · +${row.who.length - 4}` : "") }) : null,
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

/* The ten places with the most stories, as buttons under the map. Who was hit is in the log, and on each point's card. */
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
  const F = figures(), none = F ? !F.incidents : true;
  if (!ranked.length) list.append(el("li", { class: "no-place", text: !F || !ITEMS.length ? "Data not loaded" : FIND ? (FOUND.length ? "No place known for these incidents" : "Nothing to place") : state.incDay ? `No new incident on ${weekdayDate(state.incDay)}` : none ? `No incident to place in the last ${state.days} days` : "No place known for these incidents yet" }));
}

function renderMap(period) {
  const box = $("map"), { k } = mapDots(), scale = mapScale(k), { sx, sy } = scale;
  const root = svg("svg", { viewBox: `0 0 ${MAP_W} ${MAP_H}`, class: "map-main" });
  if (!LIGHT.dots) mapGrid(scale);
  const counts = incidentPlaces(period), card = mapCard(box), hits = [];
  for (const [name, lon, lat] of PLACES) {
    const row = counts.get(name);
    if (!row) continue;
    // The point itself is drawn with the light (embers.js); here its name, and what the pointer meets.
    const cx = sx(lon * k), cy = sy(lat), size = 3 + Math.min(6, Math.sqrt(row.stories) * 2);
    const g = svg("g", { class: "city-g" + (state.place === name ? " active" : ""), role: "button", tabindex: "0", "aria-label": `${name}: show its stories`, "data-place": name });
    g.append(svg("circle", { cx, cy, r: size + 5, class: "city" }));
    bindPlace(g, name, row, cx, cy, card);
    hits.push({ g, name, x: cx, y: cy, cx, cy, size, reach: 16 + size * 4, starts: row.starts, ids: row.ids, stories: row.stories, newest: row.newest });
    root.append(g);
  }
  // Names stay readable on a phone: about 11 px on screen whatever the map's width (15 map units on a wide one).
  const font = Math.min(26, Math.max(15, Math.round(11 / Math.max(0.1, (box.clientWidth || MAP_W) / MAP_W))));
  root.style.setProperty("--label", `${font}px`);
  placeLabels(hits, MAP_W, MAP_H, font);
  placeList(counts);
  // Nothing to place: said in the list, and the legend of what is not there goes (style.css, .no-hits).
  box.closest(".map-panel").classList.toggle("no-hits", !counts.size || Boolean(FIND));
  box.replaceChildren(LIGHT.canvas, root, card.node);
  setLight(box, hits);
  if (FIND || (PICKED && state.incDay)) strike(new Set(counts.keys()));  // a search or a day picked: its places answer
  if (ARRIVED.size) strike(ARRIVED);
  ARRIVED.clear();
  box.onkeydown = (e) => { if (e.key === "Escape") card.hide(); };
  box.onclick = (e) => { if (!e.target.closest(".city-g")) card.hide(); };
}
