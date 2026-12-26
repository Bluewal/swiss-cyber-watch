/* Swiss Cyber Watch: the incident log: who was hit, day by day, and what is new to the reader. */
"use strict";

// The incident log, by day, the latest first. Under a day: the incidents first reported that day, the organisation
// first; then, small, the incidents known before that the press wrote about again ("still in the news"). A fact, not a
// judgement: no date or outlet tells whether an article brings news (four rules tried on 25.12.2026, each one wrong
// somewhere), so the headline says it. An article of the same day joins its incident.
// A line opens to show every article of the incident. Shown at first: every incident of today, at least INC_MIN and at
// most INC_MAX (fewer on a phone); the rest behind a button that says how many of today's it hides. The red dot and
// the lit name mark an incident first reported in the last 24 h; the yellow dot is lit for an article of the last 24 h.
// NARROW: the map is under the log, not beside it (style.css, .grid.board).
const NARROW = window.matchMedia("(max-width: 1080px)").matches;
const INC_MIN = NARROW ? 5 : 3, INC_MAX = NARROW ? 6 : 9;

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

// started: when it was first reported. lead: its headline. dated: no day above the line, so its age is written.
function incidentLine(c, started, lead = c.latest, dated = false) {
  const ordered = [lead, ...c.items.filter((i) => i !== lead)];
  const place = c.items.flatMap((i) => i.places || [])[0];
  const s = c.sources.size, recent = Date.now() - Date.parse(started) < 86400e3;
  // A place no article names, only where the organisation hit is based (collector: ai_seat), says so.
  const seat = place && !c.items.some((i) => (i.places || []).includes(place) && !i.place_seat);
  // The municipality itself, as in the register; the map counts it at its nearest point.
  const town = (c.items.find((i) => i.town) || {}).town || place;
  const where = town && (seat ? `${town} (head office)` : town);
  const st = storyStatus(c), fresh = st && st.kind === "new";
  // Each piece kept whole: a narrow screen breaks the line between pieces, never inside one ("5 h" / "ago").
  // A known story's new articles are counted here, beside its sources, not before its title.
  const added = st && st.kind === "updated"
    ? el("span", { class: "seg added", title: `${st.added} new article${st.added > 1 ? "s" : ""} since you last saw it`, text: `+${st.added} new` }) : null;
  const rest = [];
  for (const piece of [s > 1 ? `${s} sources` : outlet(lead), added, recent || dated ? ago(started) : null]) {
    if (!piece) continue;
    if (rest.length) rest.push("\u00a0· ");
    rest.push(typeof piece === "string" ? el("span", { class: "seg", text: piece }) : piece);
  }
  // The organisation hit, under the register's name for it, and where: first, readable whatever the headline's language.
  const org = storyOrg(c);
  const row = el("details", { class: "inc-row" + (recent ? " recent" : "") + (fresh ? " fresh" : ""), "data-start": String(Date.parse(started)), ...linkedTo(c) },
    el("summary", {},
      el("span", { class: "dot", "aria-hidden": "true" }),
      el("span", { class: "who" }, org ? el("strong", { class: "org", translate: "no", text: org }) : null, fresh ? statusPill(st) : null,
        where ? el("span", { class: "where", text: where }) : null),
      el("span", { class: "t" }, recapPill(lead), link(lead.link, lead.title)),
      el("span", { class: "m" }, ...rest)));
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

// An incident known before, in the news again that day: its name and that day's headline.
function stillLine(c, item) {
  const org = storyOrg(c);
  return el("div", { class: "inc-still" + (Date.now() - Date.parse(item.published) < 86400e3 ? " recent" : ""), ...linkedTo(c) },
    el("span", { class: "dot", "aria-hidden": "true" }),
    el("p", {}, org ? el("strong", { translate: "no", text: org }) : null, " ", recapPill(item), link(item.link, item.title)));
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
    for (const i of news.length || start >= since ? news : about) at(Date.parse(i.published)).still.push({ c, item: i, t: Date.parse(i.published) });
  }
  const latest = (a, b) => b.t - a.t;
  for (const d of days.values()) { d.first.sort(latest); d.still.sort(latest); }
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

let LOG_COUNT = 0;  // the number last shown above the log

function renderIncidents(period) {
  renderCommand();
  const box = $("incidents");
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
  if (F && !state.place && list.length) {
    // The number runs from the one shown to the one of the period picked (21 -> 34).
    const n = el("b", { "data-v": String(LOG_COUNT || F.incidents) });
    if (F.incidents) countUp(n, F.incidents);
    LOG_COUNT = F.incidents;
    const partial = partialPeriod() ? ` · incomplete before ${shortDate(localDay(coverageStart()))}` : "";
    box.append(el("p", { class: "inc-count" + (F.incidents ? "" : " nil") }, ...(F.incidents ? [n, el("span", { class: "k", text: "new" })] : ["no new incident"]),
      el("span", { text: ` in ${state.days} days${partial}` })));
  }
  if (state.place) {
    const clear = el("button", { type: "button", class: "chip active inc-place", "aria-label": `Remove the ${state.place} filter` },
      `${state.place} · ${list.length} of ${all.length}`, el("b", { text: "✕" }));
    clear.addEventListener("click", () => selectPlace(null, false));
    box.append(clear);
  }
  const started = (c) => (F && F.incident_started && F.incident_started[c.items[0].cluster]) || c.items[c.items.length - 1].published;
  const days = logDays(list, started), total = days.reduce((n, d) => n + d.first.length, 0);
  const now = dayKey(Date.now()), isToday = (d) => dayKey(d.t) === now;
  const today = (days.find(isToday) || { first: [] }).first.length;
  // Said only when the sources were read: a site that stopped collecting does not know.
  const noneToday = !today && total > 0 && !state.place && Date.now() - Date.parse(META.generated) < STALE_MS;
  if (noneToday && !days.some(isToday)) days.unshift({ t: Date.now(), first: [], still: [] });
  const first = Math.min(total, Math.max(INC_MIN, Math.min(today, INC_MAX)));
  const more = $("inc-more");
  const grid = box.closest(".grid");
  // Opened on purpose, the list may run longer than the map beside it: the map panel then keeps its own height.
  grid.classList.toggle("inc-open", state.incOpen && total > first);
  const earlier = state.place || list.length >= QUIET_MIN ? [] : earlierIncidents(list, list.length ? QUIET_MIN - list.length : 3);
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
      if (rows.length || (whole && (d.still.length || isToday(d)))) {
        log.append(el("div", { class: "inc-day", ...(d.first.length ? { "data-start": String(Math.max(...d.first.map((e) => e.t))) } : {}) }, el("span", { text: dayLabel(d.t) }), noneToday && isToday(d) ? el("span", { text: "no new incident" }) : d.first.length ? el("span", { class: "n", text: `${d.first.length} new` }) : null),
          el("div", { class: "inc-group" }, ...rows.map((e) => incidentLine(e.c, new Date(e.t).toISOString(), e.lead)),
            whole && d.still.length ? el("div", { class: "inc-stills" }, el("p", { text: "still in the news" }), ...d.still.map((e) => stillLine(e.c, e.item))) : null));
      }
      if (!whole || (!n && !all)) break;
    }
  };
  box.append(log);
  // Beside the map (wide screens), older incidents fill the room left under today's, up to INC_MAX lines,
  // as long as the list stays within the map's own height.
  let shown = state.incOpen ? total : first;
  draw(shown);
  if (earlier.length) {
    const shown90 = ((STATS.periods || {})["90"] || {}).incident_started || {};
    box.append(el("div", { class: "inc-day" }, el("span", { text: "earlier" }), el("span", { text: `before the last ${state.days} days` })),
      el("div", { class: "inc-group" }, ...earlier.map((c) => incidentLine(c, shown90[c.items[0].cluster] || c.newest.published, c.latest, true))));
  }
  const most = Math.min(total, INC_MAX);
  if (!state.incOpen && !NARROW && shown < most) {
    grid.classList.add("inc-measure");
    const room = grid.querySelector(".map-panel").offsetHeight, panel = box.closest(".inc-panel");
    while (shown < most && panel.offsetHeight <= room) draw(++shown);
    if (shown > first && panel.offsetHeight > room) draw(--shown);
    grid.classList.remove("inc-measure");
  }
  const hiddenToday = Math.max(0, today - shown);
  more.hidden = state.incOpen ? total <= first : total <= shown;
  more.textContent = state.incOpen ? "show less"
    : `show ${total - shown} ${hiddenToday ? "more" : "older"}` + (hiddenToday ? ` · ${hiddenToday} from today` : "");
  more.classList.toggle("alert", hiddenToday > 0);
  lightList();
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
      state.place = null; state.incOpen = true;
      renderPeriod();
    }
    goTo("h-incidents");
  });
}
