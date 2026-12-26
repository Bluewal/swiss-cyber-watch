/* Swiss Cyber Watch: the search. The command in the header is where one types: a company, a place, a canton, a word of a
   headline. The log and the map then answer for the whole collection, not for the period picked. */
"use strict";

// The cantons under the names people type, in the country's languages and in English (folded, as `fold` does).
const CANTONS = { AG: "aargau argovie argovia", AI: "appenzell", AR: "appenzell", BE: "bern berne berna", BL: "baselland bale-campagne", BS: "basel bale basilea",
  FR: "fribourg freiburg friburgo", GE: "geneva geneve genf ginevra", GL: "glarus glaris glarona", GR: "graubunden grisons grigioni", JU: "jura", LU: "lucerne luzern lucerna",
  NE: "neuchatel neuenburg", NW: "nidwalden nidwald", OW: "obwalden obwald", SG: "st. gallen saint-gall san gallo", SH: "schaffhausen schaffhouse sciaffusa", SO: "solothurn soleure soletta",
  SZ: "schwyz svitto", TG: "thurgau thurgovie turgovia", TI: "ticino tessin", UR: "uri", VD: "vaud waadt", VS: "valais wallis vallese", ZG: "zug zoug zugo", ZH: "zurich zurigo" };

let FIND = "", FOUND = [], REGISTER = null, PLACE_WORDS = new Map();

// What each article's incident is known by: its canton comes from the register's file, read when the search first opens.
async function loadRegister() {
  if (REGISTER) return;
  REGISTER = new Map();
  const year = new Date().getFullYear();
  const [now, before, places] = await Promise.all([getJSON(`data/register-${year}.json`, null, false), new Date().getMonth() < 3 ? getJSON(`data/register-${year - 1}.json`, null, false) : null, getJSON("data/places.json", {})]);
  for (const file of [now, before]) for (const e of (file && file.incidents) || []) for (const a of e.articles) REGISTER.set(a.id, e.canton);
  PLACE_WORDS = new Map((places.places || []).map((p) => [p.name, p.words.map((w) => w.replace("*", "")).join(" ")]));
  if (FIND) search(FIND);
}

function textOf(c) {
  const canton = c.items.map((i) => REGISTER && REGISTER.get(i.id)).find(Boolean) || "", places = [...storyPlaces(c)];
  // A recap names other organisations too: its headline would bring this incident for all of them.
  return fold([storyOrg(c), ...c.items.flatMap((i) => [i.org, i.town, i.recap ? "" : i.title]), ...places, ...places.map((p) => PLACE_WORDS.get(p)), canton && CANTONS[canton]].filter(Boolean).join(" · "));
}

// A word matches the start of a word: "bern" finds Bern and Berne, not "Hubernetes".
function findIncidents(query) {
  const words = fold(query).split(/[^\p{L}\p{N}]+/u).filter(Boolean);
  if (!words.length) return [];
  return clusters(ITEMS.filter((i) => i.swiss)).filter((c) => c.latest.category === "incident").filter((c) => {
    const text = ` ${textOf(c).replace(/[^\p{L}\p{N}]+/gu, " ")}`;
    return words.every((w) => text.includes(` ${w}`));
  }).sort((a, b) => begun(b) - begun(a));
}
const begun = (c) => Date.parse((((STATS.periods || {})["90"] || {}).incident_started || {})[c.items[0].cluster] || c.items[c.items.length - 1].published);

// The terminal's answer, under the command: how many, and who.
function findOutput() {
  const out = $("find-out");
  if (/^sudo\b/i.test(FIND)) { out.className = "find-out no"; out.textContent = "This incident will be reported."; return; }
  out.className = "find-out";
  if (!FIND) { out.textContent = "a company, a place, a canton, a word of a headline"; return; }
  const orgs = [...new Set(FOUND.map(storyOrg).filter(Boolean))], n = FOUND.length;
  if (!n) { out.textContent = "no incident found"; return; }
  out.replaceChildren(el("b", { text: `${n} incident${n > 1 ? "s" : ""}` }), orgs.length ? ` · ${orgs.slice(0, 4).join(", ")}${orgs.length > 4 ? "…" : ""}` : "");
}

function search(text) {
  const was = FOUND.map((c) => c.items[0].cluster).join(), had = Boolean(FIND);
  FIND = text.trim();
  FOUND = FIND ? findIncidents(FIND) : [];
  document.body.classList.toggle("finding", Boolean(FIND));
  findOutput();
  if (!FIND && !had) return;
  if (state.place && FIND) { state.place = null; }
  state.incOpen = false;
  try { history.replaceState(null, "", FIND ? `#find-${encodeURIComponent(FIND)}` : location.pathname); } catch (e) { /* sandboxed frames */ }
  // The map scans the country again when its answer changes, not at every letter.
  if (was !== FOUND.map((c) => c.items[0].cluster).join() || had !== Boolean(FIND)) { MAP_SCAN = true; settle(); renderPeriod(); }
  else renderIncidents(inPeriod(ITEMS));
}

/* The log while searching: every incident found, by day, whatever the period picked. */
function renderFound(box) {
  const list = state.place ? FOUND.filter((c) => clusterInPlace(c, state.place)) : FOUND, more = $("inc-more"), grid = box.closest(".grid");
  const clear = el("button", { type: "button", class: "chip active inc-place", "aria-label": "Clear the search" }, `“${FIND}”${state.place ? ` in ${state.place}` : ""}`, el("b", { text: "✕" }));
  clear.addEventListener("click", closeFind);
  box.replaceChildren(el("p", { class: "inc-count inc-found" }, ...(list.length ? [el("b", { text: String(list.length) }), el("span", { class: "k", text: "found" })] : [el("span", { text: "nothing found" })]), clear));
  const start = coverageStart();
  if (!list.length) box.append(el("p", { class: "empty find-none", text: `The press reports read${start ? ` since ${shortDate(localDay(start))}` : ""} name no such incident. It does not prove that nothing happened.` }));
  const first = NARROW ? 5 : 4, shown = state.incOpen ? list.length : first, log = el("div", { class: "inc-log" });
  let day = null, group = null;
  for (const c of list.slice(0, shown)) {
    const t = begun(c), k = dayKey(t);
    if (k !== day) { day = k; group = el("div", { class: "inc-group" }); log.append(el("div", { class: "inc-day" }, el("span", { text: dayLabel(t) })), group); }
    group.append(incidentLine(c, new Date(t).toISOString()));
  }
  box.append(log);
  grid.classList.toggle("inc-open", state.incOpen && list.length > first);
  more.hidden = list.length <= first;
  more.textContent = state.incOpen ? "show less" : `show ${list.length - first} older`;
  more.classList.remove("alert");
}

function openFind() {
  loadRegister();
  document.body.classList.add("find-open");
  $("find").focus();
  findOutput();
}
function closeFind() {
  $("find").value = "";
  search("");
  document.body.classList.remove("find-open");
  $("find").blur();
}

function bindFind() {
  const input = $("find");
  let timer;
  $("cmd-idle").addEventListener("click", openFind);
  $("find-go").addEventListener("click", openFind);
  $("find-x").addEventListener("click", closeFind);
  input.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(() => search(input.value), 160); });
  input.addEventListener("blur", () => { if (!input.value.trim()) setTimeout(() => { if (document.activeElement !== input && !input.value.trim()) closeFind(); }, 150); });
  $("cmdline").addEventListener("submit", (e) => {
    e.preventDefault();
    clearTimeout(timer); search(input.value);
    // Enter: the keyboard goes, the answer comes into view.
    input.blur();
    if (FOUND.length) $("h-incidents").closest("section").scrollIntoView({ behavior: REDUCED ? "auto" : "smooth", block: "nearest" });
  });
  document.addEventListener("keydown", (e) => {
    const typing = /^(INPUT|SELECT|TEXTAREA)$/.test((e.target || {}).tagName || "");
    if (e.key === "/" && !typing && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); window.scrollTo({ top: 0, behavior: REDUCED ? "auto" : "smooth" }); openFind(); }
    if (e.key === "Escape" && document.body.classList.contains("find-open") && (e.target === input || !typing)) closeFind();
  });
}

// A search can be shared: #find-valais.
function findFromHash() {
  const m = /^#find-(.+)$/.exec(location.hash || "");
  if (!m) return;
  let text = "";
  try { text = decodeURIComponent(m[1]).slice(0, 60); } catch (e) { return; }
  $("find").value = text;
  loadRegister();
  document.body.classList.add("find-open");
  search(text);
}
