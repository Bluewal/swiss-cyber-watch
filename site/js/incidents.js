/* Swiss Cyber Watch: the incident log: who was hit, day by day, and what is new to the reader. */
"use strict";

// The incident log, by day, the latest first. Above it, the period day by day: a point for each incident first reported
// that day; a day picked there shows that day alone, in the log and on the map. Under a day: the incidents first
// reported that day, the organisation first, the most covered first; each one on one line, once. Then the
// incidents known before that the press wrote about again that day ("update"). A fact, not a judgement: no date or outlet
// tells whether an article brings news (four rules tried on 25.12.2026, each one wrong somewhere), so the headline says it. An article of the same day joins its incident.
// A line opens to show every article of the incident. Shown at first: every incident of today, at least INC_MIN and at
// most INC_MAX (fewer on a phone); the rest behind a button that says how many of today's it hides. The red dot and
// the lit name mark an incident first reported in the last 24 h; the yellow dot is lit for an article of the last 24 h.
// NARROW: the map is under the log, not beside it (style.css, .grid.board).
// Read again when the window crosses that width: opened narrow, then widened, the log kept the phone's length and left
// the map in the middle of an empty panel (27.12.2026). The page is drawn again after a resize (main.js).
const NARROW_MQ = window.matchMedia("(max-width: 1080px)");
let NARROW, INC_MIN, INC_MAX;
const setNarrow = () => { NARROW = NARROW_MQ.matches; INC_MIN = NARROW ? 5 : 4; INC_MAX = NARROW ? 6 : 9; };
setNarrow();
NARROW_MQ.addEventListener("change", setNarrow);

function dayKey(t) {
  const d = new Date(t);
  return `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;
}

function dayLabel(t, now = Date.now()) {
  const date = writeHeading(new Date(t));
  if (dayKey(t) === dayKey(now)) return `today · ${date}`;
  if (dayKey(t) === dayKey(now - 86400e3)) return `yesterday · ${date}`;
  return date;
}

// The day as the heading of its incidents: "Today", then its date, quieter; an older day is its date.
function dayHead(t) {
  const [name, date] = dayLabel(t).split(" · ");
  return el("span", { class: "d" }, date ? name[0].toUpperCase() + name.slice(1) : name, date ? el("span", { class: "d-date", text: ` ${date}` }) : null);
}

// A new story lights up once, when it first appears; a redraw (period switch, fonts loaded, live update)
// continues the same animation instead of starting it again, and after it no longer glows.
// A reload in the same visit keeps the "new" tags but does not light them up again (like the opening
// animation, once per visit); a story that arrives while the page is open always lights up.
const GLOW_MS = 2600, GLOWED = new Map();
let GLOW_ON_LOAD = true, FIRST_RENDER_DONE = false;
try { GLOW_ON_LOAD = sessionStorage.getItem("scw-booted") !== "1"; } catch (e) { /* storage blocked */ }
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
    ? el("span", { class: "new-pill", title: "new to you", text: "new" })
    : el("span", { class: "new-pill upd-pill", title: `${st.added} new article${st.added > 1 ? "s" : ""} since you last saw it`, text: `+${st.added}` });
}

const linkedTo = (c) => ({ "data-ids": c.items.map((i) => i.id.slice(0, 8)).join(" "),
  "data-places": [...new Set(c.items.flatMap((i) => i.places || []))].join("|") });

// The days of the period, oldest first ("2026-12-21"), as the strip above the log shows them.
// The period is counted in hours back from the last collection, so it starts in the middle of a day: that first day is
// shown only when something happened in it.
function logDaysShown(begun, updates) {
  const end = dataTime(), days = localDays(end - state.days * 86400e3, end);
  if (days.length > state.days && !begun.get(days[0]) && !updates.get(days[0])) days.shift();
  return days;
}
// Seven days fit as boxes; a longer period is drawn as bars.
const BOXES = 8;
let DAYS = [];  // the days drawn above the log
let PICKED = false;  // a day was just picked or left: the log comes in line by line, once

// The colour of a day: the map's own, from the hour of the report to two weeks later (embers.js).
const dayInk = (day) => paint(emberAt(Math.max(0, (Date.parse(localDay(Date.now())) - Date.parse(day)) / 86400e3)).rgb);

// A day picked: that day alone, in the log and on the map; picked again, or "show the whole week" under the log: every
// day. The boxes are drawn again, so the keyboard is given back the one it was on.
function pickLogDay(day, from = state.incDay) {
  state.incDay = day; state.incOpen = false; state.updOpen = false;
  PICKED = true;
  renderPeriod();
  PICKED = false;
  const box = document.querySelector(`.wk-day[data-day="${from}"]`);
  if (box) box.focus({ preventScroll: true });
}

// The period day by day: a point per incident first reported that day; on a day with
// none, a ring per incident written about again. Both in one box were hard to read (27.12.2026).
function dayStrip(days, begun, updates) {
  const today = localDay(Date.now()), many = days.length > BOXES, most = Math.max(1, ...days.map((d) => begun.get(d) || 0));
  const strip = el("div", { class: "wk" + (many ? " many" : ""), role: "group", "aria-label": `New incidents per day, last ${state.days} days` });
  for (const d of days) {
    const n = begun.get(d) || 0, now = d === today, upd = updates.get(d) || 0;
    const said = `${weekdayDate(d)}: ${n ? `${n} new incident${n > 1 ? "s" : ""}` : "no new incident"}${upd ? `, ${upd} update${upd > 1 ? "s" : ""}` : ""}`;
    const b = el("button", { type: "button", class: "wk-day" + (now ? " today" : "") + (state.incDay === d ? " active" : "") + (n || upd ? "" : " none"),
      "aria-pressed": String(state.incDay === d), "aria-label": said, title: said, "data-day": d });
    b.style.setProperty("--ember", dayInk(d));
    if (many) {
      const bar = el("span", { class: "wk-bar" });
      bar.style.height = `${Math.round(100 * n / most)}%`;
      b.append(bar);
    } else {
      const dots = el("span", { class: "wk-dots" });
      for (let i = 0; i < Math.min(n, 14); i++) dots.append(el("span", { class: "wk-dot" }));
      if (!n) for (let i = 0; i < Math.min(upd, 6); i++) dots.append(el("span", { class: "wk-ring" }));
      b.append(now ? el("span", { class: "wk-l" }, el("span", { class: "wk-long", text: "today" }), el("span", { class: "wk-short", text: "now" })) : el("span", { class: "wk-l" }, weekdayDate(d).split(" ")[0], el("span", { class: "wk-date", text: ` ${weekdayDate(d).split(" ").slice(1).join(" ")}` })), dots,
        // "2 updates" where there is room, "+2" on a phone (style.css); a day with new ones shows those only.
        el("span", { class: "wk-n" + (upd && !n ? " upd" : "") }, ...(n || !upd ? [n ? String(n) : "–"]
          : [el("span", { class: "wk-long", text: `${upd} update${upd > 1 ? "s" : ""}` }), el("span", { class: "wk-short", text: `+${upd}` })])));
    }
    b.addEventListener("click", () => pickLogDay(state.incDay === d ? null : d, d));
    strip.append(b);
  }
  if (!many) return strip;
  return el("div", { class: "wk-wrap" }, strip, el("div", { class: "wk-ends" }, el("span", { text: shortDate(days[0]) }), el("span", { text: "today" })));
}


// started: when it was first reported. lead: its headline. dated: no day above the line, so its age is written.
function incidentLine(c, started, lead = c.latest, dated = false) {
  const ordered = [lead, ...c.items.filter((i) => i !== lead)];
  const s = c.sources.size, recent = Date.now() - Date.parse(started) < 86400e3;
  // Where the organisation is based (the map says it once for all): the municipality itself, as in the register; the map
  // counts it at its nearest point.
  const where = townOf(c);
  const st = storyStatus(c), fresh = st && st.kind === "new";
  // Each piece kept whole: a narrow screen breaks the line between pieces, never inside one ("5 h" / "ago").
  // A known story's new articles are counted here, beside its sources, not before its title.
  const added = st && st.kind === "updated"
    ? el("span", { class: "seg added", title: `${st.added} new article${st.added > 1 ? "s" : ""} since you last saw it`, text: `+${st.added} new` }) : null;
  // On the first line, after the place: what is new to the reader, and its age where no day says it.
  const rest = [added, recent || dated ? el("span", { class: "seg", text: ago(started) }) : null].filter(Boolean);
  // At the end of the line: by how many outlets it was reported.
  const count = el("span", { class: "srcn" + (s > 1 ? "" : " one"), title: s > 1 ? `${s} sources` : outlet(lead) },
    ...(s > 1 ? [el("b", { text: String(s) }), el("span", { class: "u", text: " sources" })] : [outlet(lead)]));
  // The organisation hit, under the register's name for it, and where: first, readable whatever the headline's language.
  const org = storyOrg(c);
  const row = el("details", { class: "inc-row" + (recent ? " recent" : "") + (fresh ? " fresh" : ""), ...linkedTo(c) },
    el("summary", {},
      el("span", { class: "dot", "aria-hidden": "true" }),
      el("span", { class: "who" }, org ? el("strong", { class: "org", translate: "no", text: org }) : null, fresh ? statusPill(st) : null,
        where ? el("span", { class: "where", text: where }) : null, ...rest),
      el("span", { class: "t" }, recapPill(lead), link(lead.link, lead.title)),
      el("span", { class: "cv" }, count)));
  if (fresh) glow(row, c.items[0].cluster);
  const ul = el("ul");
  for (const item of ordered) {
    // Opened, the story shows which of its articles are new to the reader.
    ul.append(el("li", st && isNewItem(item) ? { class: "new-art", title: "new to you" } : {}, recapPill(item), link(item.link, item.title), " ",
      el("span", { class: "info", text: `· ${outlet(item)} · ${ago(item.published)}` })));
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

// An incident known before, written about again that day: its name, which leads to its own line (or to the register when
// that line is no longer in the period), and that day's headline, which says what is new.
function updateLine(c, item, started) {
  const org = storyOrg(c), day = localDay(item.published);
  return el("div", { class: "inc-upd" + (day === localDay(Date.now()) ? " now" : ""), ...linkedTo(c) },
    el("span", { class: "dot", "aria-hidden": "true" }), el("span", { class: "k", text: "update" }),
    org ? el("a", { class: "u-org", href: incidentHash(c), translate: "no", title: `first reported ${shortDate(localDay(started))}`, text: org }) : null,
    el("span", { class: "u-t" }, recapPill(item), link(item.link, item.title)));
}

// The log by day, the latest first: { t, first: [incidents first reported that day], still: [in the news again] }.
function logDays(list, started) {
  const since = dataTime() - state.days * 86400e3, days = new Map();
  const at = (t) => { const k = dayKey(t); if (!days.has(k)) days.set(k, { t, first: [], still: [] }); return days.get(k); };
  for (const c of list) {
    const byDay = new Map(), start = Date.parse(started(c));
    for (const i of c.items) { const k = dayKey(Date.parse(i.published)); byDay.set(k, [...(byDay.get(k) || []), i]); }
    if (start >= since) at(start).first.push({ c, t: start, lead: leadOf(byDay.get(dayKey(start)) || c.items) });
    byDay.delete(dayKey(start));
    // An article of another kind (a warning, a recap of the week) is not news of the incident, unless it is all there is.
    const about = [...byDay.values()].map((items) => leadOf(items)), news = about.filter((i) => i.category === "incident" && !i.recap);
    for (const i of news.length || start >= since ? news : about) at(Date.parse(i.published)).still.push({ c, item: i, t: Date.parse(i.published), start });
  }
  const latest = (a, b) => b.t - a.t, covered = (a, b) => b.c.sources.size - a.c.sources.size || b.t - a.t;
  for (const d of days.values()) { d.first.sort(covered); d.still.sort(latest); }
  return [...days.values()].sort(latest);
}

// A quiet period: fewer than QUIET_MIN incidents in the log.
// It is then completed with the latest ones before
// the period, under their own heading, so the log is never an empty box and never passes them off as recent.
const QUIET_MIN = 3;
function earlierIncidents(shown, n) {
  const ids = new Set(shown.map((c) => c.items[0].cluster)), since = dataTime() - state.days * 86400e3;
  return clusters(ITEMS.filter((i) => i.swiss))
    .filter((c) => c.latest.category === "incident" && !ids.has(c.items[0].cluster) && Date.parse(c.newest.published) < since)
    .sort((a, b) => b.newest.published.localeCompare(a.newest.published)).slice(0, n);
}

// Under "no incident": the sources did answer, and when they were last read. A calm week and a site that
// stopped collecting must not look the same (renderStatus keeps it up to date).
function quietSources() {
  const node = $("quiet-src");
  if (!node || !META.generated) return;
  if (Date.now() - Date.parse(META.generated) > STALE_MS) { node.textContent = `last collection ${updatedLabel(META.generated)}`; return; }
  const sources = META.sources || [], ok = sources.filter((s) => s.ok).length;
  node.replaceChildren(el("span", { class: "seg", text: `${ok === sources.length ? ok : `${ok} of ${sources.length}`} sources working` }),
    " · ", el("span", { class: "seg", text: `collected ${updatedLabel(META.generated)}` }));
}

// No incident at all in the period: said plainly, with the next longer period drawn day by day (when was the
// last one, how busy was it before) and one click away. A fact, no praise: a quiet press is not a safe country.
function quietBlock() {
  // No article at all is a file that did not load, never a quiet country.
  if (!ITEMS.length) return el("div", { class: "quiet" }, el("p", { class: "quiet-t", text: "The articles could not be loaded" }));
  const late = !META.generated || Date.now() - Date.parse(META.generated) > STALE_MS;
  const block = el("div", { class: "quiet" },
    el("p", { class: "quiet-t", text: late ? "The data is late: no recent incident to show" : `No Swiss incident reported in the last ${state.days} days` }),
    el("p", { class: "quiet-s", id: "quiet-src" }));
  const wider = { 7: 30, 30: 90 }[state.days], F = wider && (STATS.periods || {})[String(wider)];
  if (F && F.incidents) {
    const end = dataTime(), start = coverageStart(), first = start === null ? "" : localDay(start);
    const days = localDays(end - wider * 86400e3, end), count = new Map();
    for (const t of Object.values(F.incident_started || {})) if (Date.parse(t) >= end - wider * 86400e3) count.set(localDay(t), (count.get(localDay(t)) || 0) + 1);
    const go = el("button", { type: "button", class: "quiet-go", title: `Show the last ${wider} days` },
      dayBars(days.map((d) => count.get(d) || 0), C.crit, null, days.map((d) => d < first)),
      el("span", { class: "quiet-ax" }, el("span", { text: shortDate(days[0]) }),
        el("b", { text: `${F.incidents} in the last ${wider} days →` }), el("span", { text: late ? shortDate(days[days.length - 1]) : "today" })));
    go.addEventListener("click", () => document.querySelector(`.periods button[data-days="${wider}"]`).click());
    block.append(go);
    if (days[0] < first) block.append(el("p", { class: "quiet-s", text: `Paler days: before the collection started on ${shortDate(first)}, incomplete.` }));
  }
  return block;
}

// The map and the chart under it stay as they are while the log gets shorter (a day picked) or longer (an incident or
// the whole list opened): held at their height from the click, until the log shows the period again (renderIncidents).
const side = () => document.querySelector(".board-side"), held = () => [side(), side().querySelector(".map-panel")];
function holdSide() {
  if (NARROW || side().style.minHeight) return;
  held().map((n) => [n, n.offsetHeight]).forEach(([n, h]) => { n.style.minHeight = `${h}px`; });
}
// Both bound in main.js.
const freeSide = () => held().forEach((n) => { n.style.minHeight = ""; });

// Incidents written about again today: the first UPD_MAX, the rest behind a button.
const UPD_MAX = 3;
function moreUpdates(n) {
  const b = el("button", { type: "button", class: "more upd-more", text: state.updOpen ? "show fewer updates" : `show ${n - UPD_MAX} more update${n - UPD_MAX > 1 ? "s" : ""}` });
  b.addEventListener("click", () => { state.updOpen = !state.updOpen; renderIncidents(inPeriod(ITEMS)); });
  return b;
}

function renderIncidents(period) {
  renderCommand();
  const box = $("incidents");
  if (!state.incDay && !state.incOpen) freeSide();
  if (FIND) { renderFound(box); return; }
  // Same definition as the "incidents" key figure: Swiss-related stories whose headline reports an
  // incident. All of them, the most recently reported first, so the list and the figure always agree.
  const F = figures(), byId = swissStories(period);
  const all = F ? F.incident_stories.map((id) => byId.get(id)).filter(Boolean)
    : [...byId.values()].filter((c) => c.latest.category === "incident")
        .sort((a, b) => b.newest.published.localeCompare(a.newest.published) || b.sources.size - a.sources.size);
  // A place picked on the map: its incidents only, with a chip to see them all again.
  const list = state.place ? all.filter((c) => clusterInPlace(c, state.place)) : all;
  box.replaceChildren();
  // The figure counts the incidents that began in the period: those named in red. Those in the news again are not
  // counted. A period that reaches back before the collection says so on the same line: the log never jumps.
  if (state.place) {
    const clear = el("button", { type: "button", class: "chip active inc-place", "aria-label": `Remove the ${state.place} filter` },
      `${state.place} · ${list.length} of ${all.length}`, el("b", { text: "✕" }));
    clear.addEventListener("click", () => selectPlace(null, false));
    box.append(clear);
  }
  const started = (c) => (F && F.incident_started && F.incident_started[c.items[0].cluster]) || c.items[c.items.length - 1].published;
  let days = logDays(list, started);
  const now = dayKey(Date.now()), isToday = (d) => dayKey(d.t) === now;
  // The period day by day, above the log: counted over the whole list, whatever day is picked.
  const begun = new Map(days.map((d) => [localDay(d.t), d.first.length]));
  const updates = new Map(days.map((d) => [localDay(d.t), new Set(d.still.map((e) => e.c)).size]));
  const updated = updates.get(localDay(Date.now())) || 0;
  DAYS = logDaysShown(begun, updates);
  if (state.incDay && !DAYS.includes(state.incDay)) { state.incDay = null; renderPeriods(); renderMap(period); }  // out of the period since
  // Seven empty boxes would only repeat "No incident", said under them with the month day by day (quietBlock).
  if (F && ITEMS.length && (list.length || state.place)) {
    box.append(dayStrip(DAYS, begun, updates));
    if (partialPeriod()) box.append(el("p", { class: "wk-note", text: `incomplete before ${shortDate(localDay(coverageStart()))}` }));
  }
  // A day picked above: that day alone, whole.
  if (state.incDay) {
    days = days.filter((d) => localDay(d.t) === state.incDay);
    if (!days.length) days = [{ t: Date.parse(`${state.incDay}T12:00:00`), first: [], still: [] }];
  }
  const total = days.reduce((n, d) => n + d.first.length, 0);
  const today = (days.find(isToday) || { first: [] }).first.length;
  // Said only when the sources were read: a site that stopped collecting does not know.
  const noneToday = !today && (total > 0 || updated > 0) && !state.place && !state.incDay && Date.now() - Date.parse(META.generated) < STALE_MS;
  if (noneToday && !days.some(isToday)) days.unshift({ t: Date.now(), first: [], still: [] });
  const first = Math.min(total, Math.max(INC_MIN, Math.min(today, INC_MAX)));
  const more = $("inc-more");
  const grid = box.closest(".grid");
  // Opened on purpose, the list may run longer than the map beside it: the map panel then keeps its own height.
  grid.classList.toggle("inc-open", state.incOpen && total > first);
  if (!list.length) {
    if (state.place) box.append(el("p", { class: "empty", text: `no incident here in the last ${state.days} days` }));
    else { box.append(quietBlock()); quietSources(); }
  }
  // The first n incidents, and what was still in the news on the days shown whole.
  const log = el("div", { class: "inc-log" });
  const draw = (n) => {
    const all = n >= total;
    log.replaceChildren();
    for (const d of days) {
      const rows = d.first.slice(0, n);
      n -= rows.length;
      const whole = rows.length === d.first.length;
      // An incident written about again: a line under each of those days, after the new ones.
      const again = whole ? [...new Map(d.still.map((e) => [e.c, e])).values()] : [];
      const seen = state.updOpen ? again : again.slice(0, UPD_MAX);
      if (rows.length || again.length || (whole && (isToday(d) || state.incDay))) {
        const none = !d.first.length && (state.incDay || (noneToday && isToday(d)));
        log.append(el("div", { class: "inc-day" }, dayHead(d.t), none ? el("span", { text: "no new incident" }) : d.first.length ? el("span", { class: "n", text: `${d.first.length} new` }) : null),
          el("div", { class: "inc-group" }, ...rows.map((e) => incidentLine(e.c, new Date(e.t).toISOString(), e.lead)),
            ...seen.map((e) => updateLine(e.c, e.item, e.start)), again.length > UPD_MAX ? moreUpdates(again.length) : null));
      }
      if (!whole || (!n && !all)) break;
    }
  };
  box.append(log);
  // Beside the map (wide screens), older incidents fill the room left under today's, up to INC_MAX lines,
  // as long as the list stays within the map panel's own height: the two panels end together, no empty room under either.
  let shown = state.incOpen || state.incDay ? total : first;
  draw(shown);
  const most = Math.min(total, INC_MAX);
  if (!state.incOpen && !state.incDay && !NARROW && shown < most) {
    grid.classList.add("inc-measure");
    const room = grid.querySelector(".board-side").offsetHeight, panel = box.closest(".inc-panel");
    while (shown < most && panel.offsetHeight <= room) draw(++shown);
    if (shown > first && panel.offsetHeight > room) draw(--shown);
    grid.classList.remove("inc-measure");
  }
  // A day picked or left: its lines come in one after the other (style.css, .row-in), as after a change of period.
  if (PICKED) log.querySelectorAll(".inc-day, .inc-row, .inc-upd").forEach((r, i) => { r.classList.add("row-in"); r.style.setProperty("--i", Math.min(i, 10)); });
  // A quiet period: the latest incidents before it, under their own heading. Beside the map, as many as there is room for.
  if (!state.place && !state.incDay && shown >= total) {
    const least = list.length >= QUIET_MIN ? 0 : list.length ? QUIET_MIN - list.length : 2;
    const before = ((STATS.periods || {})["90"] || {}).incident_started || {}, group = el("div", { class: "inc-group" });
    const lines = earlierIncidents(list, NARROW || state.incOpen ? least : Math.max(least, INC_MAX - total))
      .map((c) => incidentLine(c, before[c.items[0].cluster] || c.newest.published, c.latest, true));
    const part = el("div", { class: "inc-log" }, el("div", { class: "inc-day before" }, el("span", { text: "Earlier" }), el("span", { text: `before the last ${state.days} days` })), group);
    group.append(...lines);
    if (lines.length) box.append(part);
    if (lines.length > least) {
      grid.classList.add("inc-measure");
      const room = side().offsetHeight, panel = box.closest(".inc-panel");
      while (group.children.length > least && panel.offsetHeight > room) group.lastChild.remove();
      if (!group.children.length) part.remove();
      grid.classList.remove("inc-measure");
    }
  }
  const hiddenToday = Math.max(0, today - shown);
  more.hidden = state.incOpen ? total <= first : total <= shown;
  more.textContent = state.incOpen ? "show less"
    : `show ${total - shown} ${hiddenToday ? "more" : "older"}` + (hiddenToday ? ` · ${hiddenToday} from today` : "");
  more.classList.toggle("alert", hiddenToday > 0);
  if (state.incDay) { more.hidden = false; more.textContent = state.days === 7 ? "show the whole week" : `show the ${state.days} days`; more.classList.remove("alert"); }
}

// The band at the top names the incidents new to this reader, on load and with new data only: it does not change
// with the period. Articles added to a known incident are left to the marks in the log: they come all day.
let BAND = [], forgetBand = () => {};
// Every incident of the page, those under "show older" too.
const incidentIds = () => clusters(ITEMS).filter(isIncident).flatMap((c) => c.items).map(short);
function renderBand() {
  forgetBand();
  if (SEEN.base === null) { $("p-new").hidden = true; return; }
  const F = figures(), byId = swissStories(inPeriod(ITEMS));
  BAND = F ? F.incident_stories.map((id) => byId.get(id)).filter((c) => c && (storyStatus(c) || {}).kind === "new") : [];
  const orgs = [...new Set(BAND.map(storyOrg).filter(Boolean))].slice(0, 3), n = BAND.length;
  $("p-new").hidden = !n;
  $("p-new").classList.remove("read");
  // No incident to name: the articles added to known ones are read with the log.
  forgetBand = onceRead($(n ? "p-new" : "h-incidents"), () => setShown("incidents", incidentIds()));
  if (!n) return;
  $("p-new-text").textContent = orgs.length ? orgs.join(", ") : `${n} incident${n > 1 ? "s" : ""}`;
  $("p-new-more").textContent = orgs.length && n > orgs.length ? `+${n - orgs.length}` : "";
}
function bindBand() {
  const band = $("p-new");
  band.addEventListener("click", (e) => {
    e.preventDefault();
    band.classList.add("read");
    if (FIND) closeFind();
    markSeen(incidentIds());
    // One: straight to it. Several: the log, opened if one of them is below its fold.
    if (BAND.length === 1) { focusIncident(short(BAND[0].items[0])); return; }
    if (BAND.some((c) => !document.querySelector(`.inc-row[data-ids~="${short(c.items[0])}"]`))) {
      state.place = null; state.incDay = null; state.incOpen = true;
      renderPeriod();
    }
    goTo("h-incidents");
  });
}
