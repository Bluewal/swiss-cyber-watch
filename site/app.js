/* Swiss Cyber Watch — renders the static JSON written by the collector.
   All feed text goes through textContent: nothing from a feed is ever parsed as HTML. */
"use strict";

const CATS = [
  ["all", "All"], ["incident", "Incidents"], ["law", "Law enforcement"],
  ["advisory", "Threats & advisories"], ["policy", "Policy & government"], ["other", "Other"],
];
const TAG_LABEL = { incident: "Incident", law: "Law", advisory: "Advisory", policy: "Policy", other: "Other" };
const PAGE = 40;
const REDUCED = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

const state = { days: 30, cat: "all", swiss: true, source: "", q: "", shown: PAGE };
let ITEMS = [], STATS = {}, META = {};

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
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  const d = Math.round(s / 86400);
  return d === 1 ? "yesterday" : `${d} days ago`;
}

function shortDate(iso) {
  return new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
}

function countUp(node, value) {
  if (REDUCED || !Number.isFinite(value) || value === 0) { node.textContent = String(value); return; }
  const start = performance.now(), dur = 700;
  const step = (t) => {
    const p = Math.min(1, (t - start) / dur);
    node.textContent = String(Math.round(value * (1 - Math.pow(1 - p, 3))));
    if (p < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

function pct(now, before) {
  if (!before) return null;
  const v = Math.round(((now - before) / before) * 100);
  return `${v >= 0 ? "+" : ""}${v}%`;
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

function inPeriod(items) {
  const since = Date.now() - state.days * 86400e3;
  return items.filter((i) => Date.parse(i.published) >= since);
}

function clusters(items) {
  const map = new Map();
  for (const item of items) {
    if (!map.has(item.cluster)) map.set(item.cluster, []);
    map.get(item.cluster).push(item);
  }
  return [...map.values()].map((list) => {
    list.sort((a, b) => b.published.localeCompare(a.published));
    return { items: list, latest: list[0], sources: new Set(list.map((i) => i.source_name)) };
  });
}

/* ---------------------------------------------------------------- render */

function renderStatus() {
  const box = $("status"), text = $("status-text");
  if (!META.generated) { text.textContent = "Waiting for the first collection"; return; }
  const ok = (META.sources || []).filter((s) => s.ok).length;
  const total = (META.sources || []).length;
  const stale = Date.now() - Date.parse(META.generated) > 8 * 3600e3;
  box.className = "status " + (stale ? "stale" : "live");
  text.textContent = `Updated ${ago(META.generated)} · ${ok}/${total} sources`;
}

function renderKpis(period) {
  const swissClusters = clusters(period.filter((i) => i.swiss));
  countUp($("k-stories"), swissClusters.length);
  $("k-stories-sub").textContent = `last ${state.days} days, de-duplicated`;
  countUp($("k-incidents"), swissClusters.filter((c) => c.latest.category === "incident").length);
  countUp($("k-official"), period.filter((i) => i.kind === "official").length);

  const rw = STATS.ransomware;
  if (rw) {
    countUp($("k-rw30"), rw.last30);
    const d30 = pct(rw.last30, rw.last30_prev_year);
    $("k-rw30-sub").textContent = d30 ? `${d30} vs same period last year` : "claimed on leak sites";
    countUp($("k-rwytd"), rw.ytd);
    const dy = pct(rw.ytd, rw.ytd_prev_year);
    $("k-rwytd-sub").textContent = `vs ${rw.ytd_prev_year} same span last year${dy ? ` (${dy})` : ""}`;
  } else {
    $("k-rw30").textContent = "–"; $("k-rwytd").textContent = "–";
    $("k-rw30-sub").textContent = "no data yet";
  }
}

function renderIncidents(period) {
  const box = $("incidents");
  const list = clusters(period.filter((i) => i.swiss && i.category === "incident"))
    .sort((a, b) => b.sources.size - a.sources.size || b.latest.published.localeCompare(a.latest.published))
    .slice(0, 8);
  box.replaceChildren();
  if (!list.length) { box.append(el("p", { class: "empty", text: "No Swiss incident story in this period." })); return; }
  for (const c of list) {
    const first = c.items[c.items.length - 1];
    const ul = el("ul");
    for (const item of c.items.slice(0, 4)) {
      ul.append(el("li", {}, link(item.link, item.title), " ",
        el("span", { class: "info", text: `· ${item.source_name} · ${ago(item.published)}` })));
    }
    const n = c.items.length, s = c.sources.size;
    box.append(el("article", { class: "incident" },
      el("div", { class: "meta" },
        el("span", { text: `${n} ${n > 1 ? "stories" : "story"} · ${s} ${s > 1 ? "sources" : "source"}` }),
        el("span", { text: `first ${shortDate(first.published)}` })),
      ul));
  }
}

function barChart(container, series, opts) {
  // series: [{label, values: [{key, value, color}]}] stacked
  container.replaceChildren();
  // Draw at the container's real width so axis text is never stretched.
  const W = Math.max(280, Math.round(container.clientWidth || 600)), H = opts.height || 150, padL = 26, padB = 18, padT = 6;
  const max = Math.max(4, ...series.map((s) => s.values.reduce((a, v) => a + v.value, 0)));
  const nice = Math.ceil(max / 4) * 4;
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H });
  for (let i = 0; i <= 4; i++) {
    const y = padT + (H - padT - padB) * (1 - i / 4);
    root.append(svg("line", { x1: padL, x2: W, y1: y, y2: y, class: "gridline" }));
    const t = svg("text", { x: padL - 6, y: y + 3, "text-anchor": "end", class: "axis" });
    t.textContent = String((nice / 4) * i);
    root.append(t);
  }
  const slot = (W - padL) / series.length, bw = Math.max(1, slot * 0.72);
  const every = Math.ceil(series.length / (opts.labels || 8));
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
      tip.textContent = `${s.label}: ${v.value} ${v.key}`;
      r.append(tip);
      root.append(r);
    }
    if (idx % every === 0) {
      const t = svg("text", { x: x + bw / 2, y: H - 4, "text-anchor": "middle", class: "axis" });
      t.textContent = s.short || s.label;
      root.append(t);
    }
  });
  container.append(root);
}

function renderDaily(period) {
  const byDay = new Map();
  for (const c of clusters(period)) {
    const day = c.items[c.items.length - 1].published.slice(0, 10);
    const row = byDay.get(day) || { incident: 0, other: 0 };
    row[c.latest.category === "incident" ? "incident" : "other"]++;
    byDay.set(day, row);
  }
  const series = [];
  for (let i = state.days - 1; i >= 0; i--) {
    const d = new Date(Date.now() - i * 86400e3);
    const key = d.toISOString().slice(0, 10);
    const row = byDay.get(key) || { incident: 0, other: 0 };
    series.push({
      label: shortDate(key), short: shortDate(key),
      values: [
        { key: "other stories", value: row.other, color: "#3d8bfd" },
        { key: "incidents", value: row.incident, color: "#e5484d" },
      ],
    });
  }
  barChart($("daily-chart"), series, { height: 190, labels: state.days === 7 ? 7 : 10 });
}

function renderRansomware() {
  const rw = STATS.ransomware;
  const chart = $("rw-chart");
  if (!rw) { chart.replaceChildren(el("p", { class: "empty", text: "No data yet." })); return; }
  barChart(chart, rw.weekly.map((w) => ({
    label: `Week of ${shortDate(w.week)}`, short: shortDate(w.week),
    values: [{ key: "claims", value: w.count, color: "#f5a524" }],
  })), { height: 150, labels: 7 });

  const fill = (id, rows) => {
    const box = $(id), max = Math.max(1, ...rows.map((r) => r.count));
    box.replaceChildren();
    if (!rows.length) { box.append(el("li", {}, el("span", { text: "–" }))); return; }
    for (const r of rows) {
      const bar = el("i");
      bar.style.width = `${(100 * r.count) / max}%`;
      box.append(el("li", {}, bar, el("span", { text: r.name }), el("b", { text: String(r.count) })));
    }
  };
  fill("rw-groups", rw.top_groups_90d || []);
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
    .sort((a, b) => b.latest.published.localeCompare(a.latest.published));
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
  const feed = $("feed");
  feed.replaceChildren();
  if (!list.length) feed.append(el("li", {}, el("span"), el("p", { class: "empty", text: "Nothing matches these filters." })));
  for (const c of list.slice(0, state.shown)) {
    const item = c.latest;
    const others = [...c.sources].filter((s) => s !== item.source_name);
    feed.append(el("li", {},
      el("span", { class: `tag ${item.category}`, text: TAG_LABEL[item.category] || item.category }),
      el("div", {},
        el("div", { class: "title" }, link(item.link, item.title)),
        el("div", { class: "info" },
          el("span", { class: "lang", text: (item.lang || "").toUpperCase() }),
          el("span", { text: item.source_name }),
          el("span", { text: ago(item.published) }),
          others.length ? el("span", { text: `also: ${others.join(", ")}` }) : null))));
  }
  const more = $("more");
  more.hidden = list.length <= state.shown;
}

function renderSources() {
  const body = $("sources");
  body.replaceChildren();
  const select = $("f-source");
  for (const s of META.sources || []) {
    const status = s.ok ? el("span", { class: "ok", text: "working" }) : el("span", { class: "err", text: s.error === "disabled" ? "disabled" : "unreachable" });
    const name = s.url && s.kind !== "ransomware" ? link(s.url, s.name) : el("span", { text: s.name });
    body.append(el("tr", {}, el("td", {}, name), el("td", { text: s.kind }), el("td", {}, status),
      el("td", { text: s.kind === "ransomware" ? "counts only" : String(s.kept) })));
    if (s.kind !== "ransomware" && !select.querySelector(`option[value="${CSS.escape(s.id)}"]`)) {
      select.append(el("option", { value: s.id, text: s.name }));
    }
  }
}

function render() {
  const period = inPeriod(ITEMS);
  document.querySelectorAll(".periods button").forEach((b) => b.classList.toggle("active", Number(b.dataset.days) === state.days));
  renderKpis(period);
  renderIncidents(period);
  renderDaily(period);
  renderFeed(period);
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
  $("more").addEventListener("click", () => { state.shown += PAGE; renderFeed(inPeriod(ITEMS)); });
}

async function init() {
  bind();
  [ITEMS, STATS, META] = await Promise.all([
    getJSON("data/items.json", []), getJSON("data/stats.json", {}), getJSON("data/meta.json", {}),
  ]);
  if (!Array.isArray(ITEMS)) ITEMS = [];
  renderStatus();
  renderSources();
  renderRansomware();
  render();
  setInterval(renderStatus, 60e3);
  let resize;
  window.addEventListener("resize", () => {
    clearTimeout(resize);
    resize = setTimeout(() => { renderRansomware(); renderDaily(inPeriod(ITEMS)); }, 200);
  });
}

document.addEventListener("DOMContentLoaded", init);
