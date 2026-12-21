/* Swiss Cyber Watch: the incident log: one line per story, grouped by day, new since the previous visit. */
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
try { GLOW_ON_LOAD = VISIT.started || sessionStorage.getItem("scw-booted") !== "1"; } catch (e) { /* storage blocked */ }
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
    ? el("span", { class: "new-pill", title: "new since your previous visit", text: "new" })
    : el("span", { class: "new-pill upd-pill", title: `${st.added} new article${st.added > 1 ? "s" : ""} since your previous visit`, text: `+${st.added}` });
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
    ? el("span", { class: "seg added", title: `${st.added} new article${st.added > 1 ? "s" : ""} since your previous visit`, text: `+${st.added} new` }) : null;
  const rest = [];
  for (const piece of [where, s > 1 ? `${s} sources` : c.latest.source_name, added, ago(c.newest.published)]) {
    if (!piece) continue;
    if (rest.length) rest.push(" · ");
    rest.push(typeof piece === "string" ? el("span", { class: "seg", text: piece }) : piece);
  }
  // The organisation hit, as written in a headline of the story (collector: ai_target), in bold first:
  // who was hit, readable whatever the headline's language.
  const org = [c.latest, ...c.items].map((i) => i.ai_target).find(Boolean);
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
    // Opened, the story shows which of its articles came since the previous visit.
    ul.append(el("li", st && isNewItem(item) ? { class: "new-art", title: "since your previous visit" } : {}, recapPill(item), link(item.link, item.title), " ",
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
  const followUps = F && !state.place ? all.length - (F.incidents || 0) : 0;
  if (followUps > 0) {
    box.append(el("p", { class: "inc-follow", text: `${F.incidents} new · ${followUps} follow-up${followUps > 1 ? "s" : ""} of earlier incidents` }));
  }
  // Since the previous visit: new incidents and known ones with new articles, said once in the band at the
  // top (index.html, #p-visit); it leads to this log.
  if (VISIT.prev !== null && !state.place) {
    const sts = all.map(storyStatus).filter(Boolean);
    const nNew = sts.filter((x) => x.kind === "new").length, nUpd = sts.length - nNew;
    const s = (n) => (n > 1 ? "s" : "");
    const what = nNew && nUpd ? `${nNew} new · ${nUpd} updated incident${s(nUpd)}`
      : nNew ? `${nNew} new incident${s(nNew)}` : `${nUpd} incident${s(nUpd)} updated`;
    // "since your visit at 10:23", shortened on a phone to "since 10:23" (style.css, .v-long).
    const when = visitLabel(VISIT.prev), prep = /^\d/.test(when) ? (when.includes(":") ? "at " : "on ") : "";
    $("p-visit-text").replaceChildren(`${what} since `, el("span", { class: "v-long", text: `your visit ${prep}` }), when);
    $("p-visit").hidden = !sts.length;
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
    : `show ${list.length - shown} older` + (hiddenToday ? ` · ${hiddenToday} from today` : "");
  more.classList.toggle("alert", !state.incOpen && hiddenToday > 0);
}
