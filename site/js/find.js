/* Swiss Cyber Watch: the search. The command in the header is where one types: a company, a place, a canton, a word of a
   headline. The log and the map then answer for the whole collection, not for the period picked. */
"use strict";

// The cantons under the names people type, in the country's languages and in English (folded, as `fold` does).
const CANTONS = { AG: "aargau argovie argovia", AI: "appenzell", AR: "appenzell", BE: "bern berne berna", BL: "baselland bale-campagne", BS: "basel bale basilea",
  FR: "fribourg freiburg friburgo", GE: "geneva geneve genf ginevra", GL: "glarus glaris glarona", GR: "graubunden grisons grigioni", JU: "jura", LU: "lucerne luzern lucerna",
  NE: "neuchatel neuenburg", NW: "nidwalden nidwald", OW: "obwalden obwald", SG: "st. gallen saint-gall san gallo", SH: "schaffhausen schaffhouse sciaffusa", SO: "solothurn soleure soletta",
  SZ: "schwyz svitto", TG: "thurgau thurgovie turgovia", TI: "ticino tessin", UR: "uri", VD: "vaud waadt", VS: "valais wallis vallese", ZG: "zug zoug zugo", ZH: "zurich zurigo" };

let FIND = "", FOUND = [], REGISTER = null, OLD = [], PLACE_WORDS = new Map();

// What each article's incident is known by: its canton comes from the register's file, read when the search first opens.
async function loadRegister() {
  if (REGISTER) return;
  REGISTER = new Map();
  const years = [];
  for (let y = new Date().getFullYear(); y >= 2026; y--) years.push(y);
  const [places, ...files] = await Promise.all([getJSON("data/places.json", {}), ...years.map((y) => getJSON(`data/register-${y}.json`, null, false))]);
  const here = new Set(ITEMS.map((i) => i.id)), known = new Set(PLACES.map(([name]) => name));
  OLD = [];
  for (const e of files.flatMap((f) => (f && f.incidents) || [])) {
    for (const a of e.articles) REGISTER.set(a.id, e.canton);
    // The page's articles leave after 120 days, the register keeps them: an incident only it has is found all the same.
    if (!e.articles.some((a) => here.has(a.id))) OLD.push(...e.articles.map((a) => ({ ...a, cluster: e.id, swiss: true, org: e.org, town: e.place, places: known.has(e.place) ? [e.place] : [], place_seat: e.head_office })));
  }
  PLACE_WORDS = new Map((places.places || []).map((p) => [p.name, p.words.map((w) => w.replace("*", "")).join(" ")]));
  if (FIND) search(FIND);
}

function textOf(c) {
  const canton = c.items.map((i) => REGISTER && REGISTER.get(i.id)).find(Boolean) || "", places = [...storyPlaces(c)];
  // A recap names other organisations too: its headline would bring this incident for all of them.
  return fold([storyOrg(c), ...c.items.flatMap((i) => [i.org, i.town, i.recap ? "" : i.title]), ...places, ...places.map((p) => PLACE_WORDS.get(p)), canton && CANTONS[canton]].filter(Boolean).join(" · "));
}

// A word matches the start of a word: "bern" finds Bern and Berne, not "Hubernetes".
const allIncidents = () => [...clusters(ITEMS.filter((i) => i.swiss)).filter((c) => c.latest.category === "incident"), ...clusters(OLD)];
function findIncidents(query) {
  const words = fold(query).split(/[^\p{L}\p{N}]+/u).filter(Boolean);
  if (!words.length) return [];
  return allIncidents().filter((c) => {
    const text = ` ${textOf(c).replace(/[^\p{L}\p{N}]+/gu, " ")}`;
    return words.every((w) => text.includes(` ${w}`));
  }).sort((a, b) => begun(b) - begun(a));
}
const begun = (c) => Date.parse((((STATS.periods || {})["90"] || {}).incident_started || {})[c.items[0].cluster] || c.items[c.items.length - 1].published);

// Searching folds the name and the key figures away, so the answer comes right under the command; it unfolds them after. What is
// below slides from where it was (transform only: the page is laid out once, not at every frame).
function refold(change) {
  const below = [...document.querySelectorAll("#brief, #brief ~ *")], top = (n) => n.getBoundingClientRect().top;
  const was = below.map(top);
  change();
  if (REDUCED || !document.body.animate) return;
  below.forEach((n, i) => {
    const by = was[i] - top(n);
    if (Math.abs(by) > 1) n.animate([{ transform: `translateY(${by}px)` }, { transform: "none" }], { duration: 380, easing: "cubic-bezier(.2, .8, .2, 1)" });
  });
}

let ANSWER = "", MAP_TIMER = 0;
function search(text) {
  const query = text.trim(), had = Boolean(FIND), sudo = /^sudo\b/i.test(query);
  $("cmdline").classList.toggle("no", sudo);
  $("find-said").textContent = sudo ? "This incident will be reported." : "";
  // From two letters: one would light half the country.
  FIND = !sudo && query.length > 1 ? query : "";
  FOUND = FIND ? findIncidents(FIND) : [];
  if (!FIND && !had) return;
  if (state.place) { state.place = null; renderFeed(ITEMS); }
  state.incOpen = false;
  if (had !== Boolean(FIND)) refold(() => document.body.classList.toggle("finding", Boolean(FIND)));
  try { history.replaceState(null, "", FIND ? `#find-${encodeURIComponent(FIND)}` : location.pathname); } catch (e) { /* sandboxed frames */ }
  settle();
  renderPeriods();
  renderIncidents(inPeriod(ITEMS));
  if (FIND) $("find-said").textContent = `${FOUND.length || "no"} incident${FOUND.length === 1 ? "" : "s"} found`;
  // The log answers at every letter; the map once, when the typing rests, and only if the answer changed.
  clearTimeout(MAP_TIMER);
  const answer = FIND && `:${FOUND.map((c) => c.items[0].cluster).join()}`;
  if (answer === ANSWER) return;
  MAP_TIMER = setTimeout(() => {
    ANSWER = answer;
    MAP_SCAN = Boolean(FOUND.length) || !FIND;
    renderMap(inPeriod(ITEMS));
    if (FOUND.length) flash();
  }, FIND ? 280 : 0);
}
// Found: the light of the title bar runs once along the command, down to the answer.
function flash() {
  const line = $("cmdline");
  line.classList.remove("found");
  void line.offsetWidth;
  line.classList.add("found");
}

// Why a line is there: the word searched, marked in the name, the place and the headline.
function markWords(node) {
  const words = fold(FIND).split(/[^\p{L}\p{N}]+/u).filter(Boolean);
  const texts = [], walk = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) if (walk.currentNode.parentNode.closest(".org, .where, .t a, li > a")) texts.push(walk.currentNode);
  for (const t of texts) {
    const letters = [...t.data], flat = letters.map((c) => fold(c) || " "), parts = [];
    let from = 0;
    for (let i = 0; i < letters.length; i++) {
      if (i && /[\p{L}\p{N}]/u.test(flat[i - 1])) continue;
      const rest = flat.slice(i, i + 60).join(""), word = words.filter((w) => rest.startsWith(w)).sort((a, b) => b.length - a.length)[0];
      if (!word) continue;
      let n = 0;
      for (let len = 0; len < word.length; n++) len += flat[i + n].length;
      parts.push(letters.slice(from, i).join(""), el("mark", { text: letters.slice(i, i + n).join("") }));
      from = i + n; i = from - 1;
    }
    if (from) t.replaceWith(...parts, letters.slice(from).join(""));
  }
  return node;
}

/* The log while searching: every incident found, by day, whatever the period picked. */
let LAST_FOUND = new Set();
function renderFound(box) {
  const list = state.place ? FOUND.filter((c) => clusterInPlace(c, state.place)) : FOUND, more = $("inc-more"), grid = box.closest(".grid");
  const n = list.length, of = [` ${n ? "of" : "in the"} ${allIncidents().length} ${n ? "in" : "incidents of"} `, el("a", { href: "/register", title: "Every incident since the collection started, kept for good", text: "the register" })];
  $("find-chip").firstChild.textContent = state.place ? `${FIND} · ${state.place}` : FIND;
  $("find-chip").setAttribute("aria-label", state.place ? `Remove the ${state.place} filter` : "Clear the search");
  box.replaceChildren(el("p", { class: "inc-count" }, ...(n ? [el("b", { text: String(n) }), el("span", { class: "k", text: "found" }), el("span", {}, ...of)] : [el("span", {}, "nothing found", ...of)])));
  const first = NARROW ? 5 : 4, shown = state.incOpen ? n : first, log = el("div", { class: "inc-log" }), was = LAST_FOUND;
  LAST_FOUND = new Set();
  let day = null, group = null, fresh = 0;
  for (const c of list.slice(0, shown)) {
    const t = begun(c), k = dayKey(t), id = c.items[0].cluster;
    if (k !== day) { day = k; group = el("div", { class: "inc-group" }); log.append(el("div", { class: "inc-day" }, el("span", { text: dayLabel(t) })), group); }
    const row = markWords(incidentLine(c, new Date(t).toISOString()));
    LAST_FOUND.add(id);
    // Only what the last letter brought moves.
    if (!was.has(id)) { row.classList.add("row-in"); row.style.setProperty("--i", fresh++); }
    // One answer: opened, with every article on it.
    if (n === 1) row.open = true;
    row.querySelector(".share-li").append(el("a", { class: "find-page", href: `/register/incident-${short(c.items[0])}`, text: "its page in the register →" }));
    group.append(row);
  }
  if (n) box.append(log);
  else box.append(el("p", { class: "find-none", text: "No press report read names such an incident. It does not prove that nothing happened." }), feedLink());
  grid.classList.toggle("inc-open", n === 1 || (state.incOpen && n > first));
  more.hidden = n <= first;
  more.textContent = state.incOpen ? "show less" : `show ${n - first} older`;
  more.classList.remove("alert");
}
// No incident, but the word is in other headlines (a warning, a law, a study): the feed has them.
function feedLink() {
  const n = clusters(ITEMS.filter((i) => i.swiss && fold(i.title).includes(fold(FIND)))).length;
  if (!n) return "";
  const go = el("button", { type: "button", class: "find-feed", text: `${n} other ${n > 1 ? "stories" : "story"} in the feed →` });
  go.addEventListener("click", () => {
    const q = FIND;
    closeFind();
    Object.assign(state, { q, cat: "all", source: "", swiss: true, day: null, shown: PAGE });
    $("f-search").value = q; $("f-source").value = ""; $("f-swiss").checked = true;
    renderFeed(ITEMS);
    goTo("h-feed");
  });
  return go;
}

function openFind() {
  loadRegister();
  if (!document.body.classList.contains("find-open")) refold(() => document.body.classList.add("find-open"));
  $("find").focus({ preventScroll: true });
}
function closeFind() {
  $("find").value = "";
  search("");
  LAST_FOUND = new Set();
  if (document.body.classList.contains("find-open")) refold(() => document.body.classList.remove("find-open"));
  $("find").blur();
}

function bindFind() {
  const input = $("find");
  if (window.matchMedia("(max-width: 600px)").matches) input.placeholder = "company, place, canton";
  let timer;
  $("find-go").addEventListener("click", openFind);
  $("find-x").addEventListener("click", closeFind);
  $("find-chip").addEventListener("click", () => (state.place ? selectPlace(null, false) : closeFind()));
  input.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(() => search(input.value), 120); });
  input.addEventListener("blur", () => { if (!input.value.trim()) setTimeout(() => { if (document.activeElement !== input && !input.value.trim() && document.body.classList.contains("find-open")) closeFind(); }, 150); });
  // Enter: a phone's keyboard goes, and the whole answer shows.
  $("cmdline").addEventListener("submit", (e) => { e.preventDefault(); clearTimeout(timer); search(input.value); if (NARROW) input.blur(); });
  // The arrows go from the command to the lines found, and back.
  document.addEventListener("keydown", (e) => {
    const typing = /^(INPUT|SELECT|TEXTAREA)$/.test((e.target || {}).tagName || "");
    if (e.key === "/" && !typing && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); window.scrollTo({ top: 0, behavior: REDUCED ? "auto" : "smooth" }); openFind(); }
    if (e.key === "Escape" && document.body.classList.contains("find-open") && (e.target === input || !typing)) closeFind();
    if (FIND && (e.key === "ArrowDown" || e.key === "ArrowUp")) {
      const stops = [input, ...document.querySelectorAll("#incidents .inc-row > summary")], at = stops.indexOf(document.activeElement);
      const next = stops[at + (e.key === "ArrowDown" ? 1 : -1)];
      if (at >= 0 && next) { e.preventDefault(); next.focus(); }
    }
  });
}

// A search can be shared: #find-valais.
function findFromHash() {
  const m = /^#find-(.+)$/.exec(location.hash || "");
  if (!m) return;
  let text = "";
  try { text = decodeURIComponent(m[1]).slice(0, 60); } catch (e) { return; }
  $("find").value = text;
  document.body.classList.add("find-open");
  loadRegister().then(() => search(text));
}
