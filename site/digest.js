/* Daily digest for X: yesterday's Swiss incidents as one post, ready to copy or to open in X's composer.
   The post is built from the dashboard's own data (data/items.json), with the dashboard's rules: a story
   is an incident when its lead article is one (lead_item() in collector/outputs.py, clusters() in app.js),
   it is new when its first article falls in the period, otherwise it is developing. No AI, no API: the
   reader posts it by hand. All text goes through textContent or a form field, never parsed as HTML.
   The pure functions at the top are also run by tests/test_digest.py (node). */
"use strict";

const TZ = "Europe/Zurich";
const SITE_HOST = "swisscyberwat.ch";
const LIMIT = 280;  // X's limit for accounts without Premium
const LANG_RANK = { fr: 0, en: 1, de: 2, it: 3 };

// Calendar day in Zurich, as "YYYY-MM-DD".
const dayOf = (t) => new Intl.DateTimeFormat("en-CA", { timeZone: TZ, year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date(t));
// Weekday of a "YYYY-MM-DD" day (0 = Sunday), whatever the time zone of the browser.
const weekday = (day) => new Date(`${day}T12:00:00Z`).getUTCDay();
const shiftDay = (day, n) => new Date(Date.parse(`${day}T12:00:00Z`) + n * 86400e3).toISOString().slice(0, 10);

// The days a digest posted on `today` covers: the day before; on Monday, Friday to Sunday.
function defaultDays(today) {
  if (weekday(today) === 1) return [shiftDay(today, -3), shiftDay(today, -2), shiftDay(today, -1)];
  return [shiftDay(today, -1)];
}
function daysBetween(from, to) {
  const out = [];
  for (let d = from; d <= to && out.length < 31; d = shiftDay(d, 1)) out.push(d);
  return out;
}

// "Fri 18 Dec", or "Fri 18 – Sun 20 Dec" for several days.
function periodLabel(days) {
  const one = (d, month) => {
    const t = new Date(`${d}T12:00:00Z`);
    const s = `${t.toLocaleDateString("en-GB", { weekday: "short", timeZone: "UTC" })} ${t.getUTCDate()}`;
    return month ? `${s} ${t.toLocaleDateString("en-GB", { month: "short", timeZone: "UTC" })}` : s;
  };
  if (days.length === 1) return one(days[0], true);
  const a = days[0], b = days[days.length - 1];
  return `${one(a, a.slice(5, 7) !== b.slice(5, 7))} – ${one(b, true)}`;
}

// Same rule as clusters() in app.js: an incident report first, then French, English, German, Italian, then the newest.
function leadOf(list) {
  return [...list].sort((a, b) => (a.category !== "incident") - (b.category !== "incident")
    || (LANG_RANK[a.lang] ?? 3) - (LANG_RANK[b.lang] ?? 3) || b.published.localeCompare(a.published))[0];
}

// The Swiss incident stories with an article in `days`: new (began then) or developing (began before).
function digestData(items, days) {
  const inDays = new Set(days);
  const stories = new Map();
  for (const i of items) {
    if (!i.swiss) continue;
    if (!stories.has(i.cluster)) stories.set(i.cluster, []);
    stories.get(i.cluster).push(i);
  }
  const fresh = [], developing = [];
  let articles = 0;
  const outlets = new Set();
  for (const i of items) if (i.swiss && inDays.has(dayOf(i.published))) { articles++; outlets.add(i.source_name); }
  for (const list of stories.values()) {
    const lead = leadOf(list);
    if (lead.category !== "incident") continue;
    const recent = list.filter((i) => inDays.has(dayOf(i.published)));
    if (!recent.length) continue;
    const start = list.map((i) => i.published).sort()[0];
    const org = [lead, ...list].map((i) => i.ai_target).find(Boolean) || "";
    const place = [...new Set(list.flatMap((i) => i.places || []))][0] || "";
    const story = { org, place, title: lead.title, link: lead.link, total: list.length, added: recent.length,
                    sources: [...new Set(list.map((i) => i.source_name))], start };
    (days.includes(dayOf(start)) ? fresh : developing).push(story);
  }
  // Most covered first: the number of outlets says how big the story is, articles break ties.
  const order = (a, b) => b.sources.length - a.sources.length || b.total - a.total || a.start.localeCompare(b.start);
  fresh.sort(order);
  developing.sort((a, b) => b.added - a.added || order(a, b));
  return { days, fresh, developing, articles, outlets: outlets.size };
}

// Name shown for a story: the organisation hit, else its headline, shortened.
function storyName(s, max = 34) {
  const name = s.org || s.title;
  return name.length > max ? `${name.slice(0, max - 1).trimEnd()}…` : name;
}
function storyLine(s, kind) {
  const where = s.place && !s.org.toLowerCase().includes(s.place.toLowerCase()) ? ` (${s.place})` : "";
  if (kind === "new") return `· ${storyName(s)}${where}${s.sources.length > 1 ? ` · ${s.sources.length} outlets` : ""}`;
  return `· ${storyName(s)}${where} · +${s.added}`;
}

// Length as X counts it (twitter-text v3): most Latin, Greek, Cyrillic... characters count 1, others 2,
// an emoji (with its modifiers) 2, a link 23 whatever its length.
const URL_RE = /(?:https?:\/\/)?(?:[a-z0-9-]+\.)+(?:ch|swiss|com|org|net|io|eu|info)\b(?:\/\S*)?/gi;
function xLength(text) {
  let n = 0;
  const rest = text.normalize("NFC").replace(URL_RE, () => { n += 23; return ""; });
  const seg = new Intl.Segmenter("en", { granularity: "grapheme" });
  for (const { segment } of seg.segment(rest)) {
    if (/\p{Extended_Pictographic}|\p{Regional_Indicator}/u.test(segment)) { n += 2; continue; }
    for (const ch of segment) {
      const c = ch.codePointAt(0);
      n += c <= 4351 || (c >= 8192 && c <= 8205) || (c >= 8208 && c <= 8223) || (c >= 8242 && c <= 8247) ? 1 : 2;
    }
  }
  return n;
}

// The post, made to fit: whole lines are left out from the least important ("+N more" said instead),
// never cut in the middle.
function composePost(d, limit = LIMIT) {
  const head = `🇨🇭 Swiss cyber · ${periodLabel(d.days)}`;
  const tail = `All sources → ${SITE_HOST}`;
  const stats = d.articles ? `📰 ${d.articles} article${d.articles > 1 ? "s" : ""} from ${d.outlets} outlet${d.outlets > 1 ? "s" : ""}` : "";
  const build = (nNew, nDev, withStats) => {
    const parts = [head, ""];
    if (d.fresh.length) {
      parts.push(`🔴 New incident${d.fresh.length > 1 ? "s" : ""}`);
      d.fresh.slice(0, nNew).forEach((s) => parts.push(storyLine(s, "new")));
      if (d.fresh.length > nNew) parts.push(`· +${d.fresh.length - nNew} more`);
    } else {
      parts.push("🟢 No new incident reported");
    }
    if (d.developing.length && !nDev) {
      parts.push("", `🔄 +${d.developing.length} developing stor${d.developing.length > 1 ? "ies" : "y"}`);
    } else if (d.developing.length) {
      parts.push("", "🔄 Developing (new articles)");
      d.developing.slice(0, nDev).forEach((s) => parts.push(storyLine(s, "dev")));
      if (d.developing.length > nDev) parts.push(`· +${d.developing.length - nDev} more`);
    }
    parts.push("");
    if (withStats && stats) parts.push(stats);
    parts.push(tail);
    return parts.join("\n");
  };
  let nNew = d.fresh.length, nDev = d.developing.length, withStats = true;
  let text = build(nNew, nDev, withStats);
  // Least important first: the article count, then developing stories, then new incidents (never below one).
  while (xLength(text) > limit) {
    if (withStats && stats) withStats = false;
    else if (nDev > 0) nDev--;
    else if (nNew > 1) nNew--;
    else break;
    text = build(nNew, nDev, withStats);
  }
  return text;
}

if (typeof module !== "undefined") module.exports = { dayOf, defaultDays, daysBetween, periodLabel, digestData, composePost, xLength, storyLine };

/* ---------------------------------------------------------------- page */

if (typeof document !== "undefined") (() => {
  const $ = (id) => document.getElementById(id);
  const el = (tag, attrs, ...kids) => {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k === "text") n.textContent = v; else if (k === "class") n.className = v; else n.setAttribute(k, v);
    }
    n.append(...kids.filter(Boolean));
    return n;
  };
  let ITEMS = [];
  const box = $("post"), count = $("count"), open = $("open-x");

  function update() {
    const n = xLength(box.value);
    count.textContent = `${n} / ${LIMIT}`;
    count.className = n > LIMIT ? "count over" : "count";
    open.setAttribute("href", `https://x.com/intent/post?text=${encodeURIComponent(box.value)}`);
  }

  function render() {
    const days = daysBetween($("from").value, $("to").value);
    if (!days.length) return;
    const d = digestData(ITEMS, days);
    box.value = composePost(d);
    update();
    // Every story with its headline and sources, to check before posting and to add a word by hand.
    const list = $("stories");
    list.replaceChildren();
    for (const [kind, label, stories] of [["new", "New", d.fresh], ["dev", "Developing", d.developing]]) {
      if (!stories.length) continue;
      list.append(el("h3", { text: `${label} (${stories.length})` }));
      const ul = el("ul", { class: "steps" });
      for (const s of stories) {
        ul.append(el("li", {}, el("strong", { text: storyLine(s, kind).slice(2) }), " — ",
          el("a", { href: s.link, rel: "noopener noreferrer", target: "_blank", text: s.title }),
          el("span", { class: "muted", text: ` (${s.sources.join(", ")})` })));
      }
      list.append(ul);
    }
    if (!list.childElementCount) list.append(el("p", { class: "muted", text: "No incident story in this period." }));
  }

  const today = dayOf(Date.now()), days = defaultDays(today);
  $("from").value = days[0];
  $("to").value = days[days.length - 1];
  for (const id of ["from", "to"]) $(id).addEventListener("change", render);
  box.addEventListener("input", update);
  $("copy").addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(box.value); $("copy").textContent = "copied"; }
    catch (e) { box.select(); $("copy").textContent = "select + copy"; }
    setTimeout(() => { $("copy").textContent = "copy"; }, 2000);
  });
  $("reset").addEventListener("click", render);

  fetch("data/items.json", { cache: "no-cache" })
    .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
    .then((items) => { ITEMS = items; render(); })
    .catch(() => { box.value = "The data could not be loaded. Try again in a moment."; update(); });
})();
