/* Swiss Cyber Watch: the incident log: one line per story, grouped by day, and what is new to the reader. */
"use strict";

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
    ? el("span", { class: "new-pill", title: "new to you: not on your screen yet", text: "new" })
    : el("span", { class: "new-pill upd-pill", title: `${st.added} new article${st.added > 1 ? "s" : ""} since you last saw it`, text: `+${st.added}` });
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
    ? el("span", { class: "seg added", title: `${st.added} new article${st.added > 1 ? "s" : ""} since you last saw it`, text: `+${st.added} new` }) : null;
  const rest = [];
  for (const piece of [where, s > 1 ? `${s} sources` : c.latest.source_name, added, ago(c.newest.published)]) {
    if (!piece) continue;
    if (rest.length) rest.push("\u00a0· ");
    rest.push(typeof piece === "string" ? el("span", { class: "seg", text: piece }) : piece);
  }
  // The organisation hit, as written in a headline of the story (collector: ai_target), in bold first:
  // who was hit, readable whatever the headline's language.
  const org = storyOrg(c);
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
    // Opened, the story shows which of its articles are new to the reader.
    ul.append(el("li", st && isNewItem(item) ? { class: "new-art", title: "new to you" } : {}, recapPill(item), link(item.link, item.title), " ",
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

// A quiet period: fewer than QUIET_MIN incidents in the log (one more beside the map, where there is room).
// It is then completed with the latest ones before
// the period, under their own heading, so the log is never an empty box and never passes them off as recent.
const QUIET_MIN = NARROW ? 3 : 4;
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
  // A period that reaches back before the collection says so on the same line: the log never jumps.
  const followUps = F && !state.place ? all.length - (F.incidents || 0) : 0;
  if (F && !state.place && (F.incidents || followUps > 0)) {
    const parts = [F.incidents ? " new" : "No new incident"];
    if (followUps > 0) parts.push(`${followUps} follow-up${followUps > 1 ? "s" : ""} of earlier ${F.incidents ? "incidents" : "ones"}`);
    if (partialPeriod()) parts.push(`incomplete before ${shortDate(localDay(coverageStart()))}`);
    // The number runs from the one shown to the one of the period picked (21 -> 34).
    const n = el("span", { "data-v": String(LOG_COUNT || F.incidents) });
    if (F.incidents) countUp(n, F.incidents);
    LOG_COUNT = F.incidents;
    box.append(el("p", { class: "inc-follow" }, F.incidents ? n : null, parts.join(" · ")));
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
  const earlier = state.place || list.length >= QUIET_MIN ? [] : earlierIncidents(list, list.length ? QUIET_MIN - list.length : 3);
  if (!list.length) {
    if (state.place) box.append(el("p", { class: "empty", text: `no incident here in the last ${state.days} days` }));
    else { box.append(quietBlock()); quietSources(); }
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
  if (earlier.length) {
    const shown90 = ((STATS.periods || {})["90"] || {}).incident_started || {};
    box.append(el("div", { class: "inc-day" }, el("span", { text: "earlier" }), el("span", { text: `before the last ${state.days} days` })),
      el("div", { class: "inc-group" }, ...earlier.map((c) => incidentLine(c, shown90[c.items[0].cluster] || null))));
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
    : `show ${list.length - shown} ${hiddenToday ? "more" : "older"}` + (hiddenToday ? ` · ${hiddenToday} from today` : "");
  more.classList.toggle("alert", !state.incOpen && hiddenToday > 0);
  watchRows();
}

// A line is seen once its headline has been on screen for three seconds, in a tab in front (core.js, SEEN).
let rowEyes = null;
const rowTimers = new Map();
function watchRows() {
  if (rowEyes) rowEyes.disconnect();
  rowTimers.forEach(clearTimeout);
  rowTimers.clear();
  if (SEEN.base === null || document.hidden) return;
  const ids = (head) => head.parentElement.dataset.ids.split(" ");
  const heads = [...document.querySelectorAll("#incidents .inc-row > summary")].filter((h) => ids(h).some((x) => !SEEN.ids.has(x)));
  if (!heads.length) return;
  if (!("IntersectionObserver" in window)) { markSeen(heads.flatMap(ids)); return; }
  rowEyes = new IntersectionObserver((entries) => {
    for (const { target, isIntersecting } of entries) {
      clearTimeout(rowTimers.get(target));
      if (!isIntersecting) continue;
      rowTimers.set(target, setTimeout(() => { rowEyes.unobserve(target); markSeen(ids(target)); bandDone(); }, 3000));
    }
  }, { threshold: 0.6, rootMargin: "-56px 0px 0px 0px" });
  heads.forEach((h) => rowEyes.observe(h));
}
document.addEventListener("visibilitychange", watchRows);

// The band at the top names the incidents new to this reader, on load and with new data only: it does not change
// with the period. Articles added to a known incident are left to the marks in the log: they come all day.
let BAND = [], bandInView = true;
function renderBand() {
  const F = figures(), byId = swissStories(inPeriod(ITEMS));
  BAND = F ? F.incident_stories.map((id) => byId.get(id)).filter((c) => c && (storyStatus(c) || {}).kind === "new") : [];
  const orgs = [...new Set(BAND.map(storyOrg).filter(Boolean))].slice(0, 3), n = BAND.length;
  $("p-new").hidden = !n;
  $("p-new").classList.remove("read");
  if (!n) return;
  $("p-new-text").textContent = orgs.length ? orgs.join(", ") : `${n} incident${n > 1 ? "s" : ""}`;
  $("p-new-more").textContent = orgs.length && n > orgs.length ? `+${n - orgs.length}` : "";
}
// All of them seen: the band goes once out of sight, or at the next load; its room stays, so nothing jumps.
function bandDone() {
  if (BAND.length && !bandInView && BAND.every((c) => c.items.some((i) => SEEN.ids.has(short(i))))) $("p-new").classList.add("read");
}
function bindBand() {
  const band = $("p-new");
  if ("IntersectionObserver" in window) new IntersectionObserver((e) => { bandInView = e[e.length - 1].isIntersecting; bandDone(); }).observe(band);
  band.addEventListener("click", (e) => {
    e.preventDefault();
    band.classList.add("read");
    // One: straight to it. Several: the log, opened if one of them is below its fold.
    if (BAND.length === 1) { focusIncident(short(BAND[0].items[0])); return; }
    if (BAND.some((c) => !document.querySelector(`.inc-row[data-ids~="${short(c.items[0])}"]`))) {
      state.place = null; state.incOpen = true;
      renderPeriod();
    }
    goTo("h-incidents");
  });
}
