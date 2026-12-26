/* Swiss Cyber Watch: the search. The command in the header is where one types: a company, a place, a canton, a word of a
   headline. The log and the map then answer for the whole collection, not for the period picked. */
"use strict";

// The cantons under the names people type, in the country's languages and in English (folded, as `fold` does).
const CANTONS = { AG: "aargau argovie argovia", AI: "appenzell", AR: "appenzell", BE: "bern berne berna", BL: "baselland bale-campagne", BS: "basel bale basilea",
  FR: "fribourg freiburg friburgo", GE: "geneva geneve genf ginevra", GL: "glarus glaris glarona", GR: "graubunden grisons grigioni", JU: "jura", LU: "lucerne luzern lucerna",
  NE: "neuchatel neuenburg", NW: "nidwalden nidwald", OW: "obwalden obwald", SG: "st. gallen saint-gall san gallo", SH: "schaffhausen schaffhouse sciaffusa", SO: "solothurn soleure soletta",
  SZ: "schwyz svitto", TG: "thurgau thurgovie turgovia", TI: "ticino tessin", UR: "uri", VD: "vaud waadt", VS: "valais wallis vallese", ZG: "zug zoug zugo", ZH: "zurich zurigo" };

let FIND = "", FOUND = [], REGISTER = null, OLD = [], PLACE_WORDS = new Map(), SHOWN = 0;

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
    if (!e.articles.some((a) => here.has(a.id))) OLD.push(...e.articles.map((a) => ({ ...a, old: true, cluster: e.id, swiss: true, org: e.org, town: e.place, places: known.has(e.place) ? [e.place] : [], place_seat: e.head_office })));
  }
  PLACE_WORDS = new Map((places.places || []).map((p) => [p.name, p.words.map((w) => w.replace("*", "")).join(" ")]));
  if (FIND) search(FIND);
}

// Folding a year of headlines at every letter would be felt: the text of an incident is made once.
const TEXTS = new WeakMap(), INCIDENTS = { items: null, old: null, list: [] };
function textOf(c) {
  if (!TEXTS.has(c)) TEXTS.set(c, ` ${wordsOf(c).replace(/[^\p{L}\p{N}]+/gu, " ")}`);
  return TEXTS.get(c);
}
function wordsOf(c) {
  const canton = c.items.map((i) => REGISTER && REGISTER.get(i.id)).find(Boolean) || "", places = [...storyPlaces(c)];
  // A recap names other organisations too: its headline would bring this incident for all of them.
  return fold([storyOrg(c), ...c.items.flatMap((i) => [i.org, i.town, i.recap ? "" : i.title]), ...places, ...places.map((p) => PLACE_WORDS.get(p)), canton && CANTONS[canton]].filter(Boolean).join(" · "));
}

// A word matches the start of a word: "bern" finds Bern and Berne, not "Hubernetes".
function allIncidents() {
  if (INCIDENTS.items !== ITEMS || INCIDENTS.old !== OLD) {
    Object.assign(INCIDENTS, { items: ITEMS, old: OLD, list: [...clusters(ITEMS.filter((i) => i.swiss)).filter((c) => c.latest.category === "incident"), ...clusters(OLD)] });
  }
  return INCIDENTS.list;
}
function findIncidents(query) {
  const words = fold(query).split(/[^\p{L}\p{N}]+/u).filter(Boolean);
  if (!words.length) return [];
  return allIncidents().filter((c) => words.every((w) => textOf(c).includes(` ${w}`))).sort((a, b) => begun(b) - begun(a));
}
const begun = (c) => Date.parse((((STATS.periods || {})["90"] || {}).incident_started || {})[c.items[0].cluster] || c.items[c.items.length - 1].published);

// Searching folds the name and the key figures away, so the answer comes right under the command; it unfolds them after. What is
// below slides from where it was (transform only: the page is laid out once, not at every frame).
let FOLDS = 0;
function refold(change) {
  const band = $("idband"), below = [...document.querySelectorAll("#brief ~ *")], top = (n) => n.getBoundingClientRect().top, run = ++FOLDS;
  document.body.classList.remove("folding", "unfolding");
  const tall = band.offsetHeight, was = below.map(top);
  change();
  if (REDUCED || !band.animate) return;
  const to = band.offsetHeight, ease = { duration: 420, easing: "cubic-bezier(.3, .8, .2, 1)" };
  if (to !== tall) {
    band.animate([{ height: `${tall}px` }, { height: `${to}px` }], ease).finished.catch(() => {}).then(() => { if (run === FOLDS) document.body.classList.remove("folding", "unfolding"); });
    document.body.classList.add(to < tall ? "folding" : "unfolding");
  }
  below.forEach((n, i) => {
    const by = was[i] - top(n);
    if (Math.abs(by) > 1) n.animate([{ transform: `translateY(${by}px)` }, { transform: "none" }], ease);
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
  state.incOpen = false; SHOWN = 0;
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
  // Four, then twenty at a time: a canton over a year is more than a list to unroll at once.
  const first = NARROW ? 5 : 4, shown = Math.min(n, SHOWN || first), log = el("div", { class: "inc-log" }), was = LAST_FOUND;
  const times = list.map(begun), months = n > 1 && times[0] - times[n - 1] > 45 * 86400e3;  // over a long time: a heading a month, the date on the line
  LAST_FOUND = new Set();
  let head = null, group = null, fresh = 0;
  list.slice(0, shown).forEach((c, i) => {
    const t = times[i], id = c.items[0].cluster, date = new Date(t), old = date.getFullYear() !== new Date().getFullYear();
    const label = months ? date.toLocaleDateString("en-GB", { month: "long", year: "numeric" }) : `${dayLabel(t)}${old ? ` ${date.getFullYear()}` : ""}`;
    if (label !== head) { head = label; group = el("div", { class: "inc-group" }); log.append(el("div", { class: "inc-day" }, el("span", { text: label })), group); }
    const row = markWords(incidentLine(c, date.toISOString()));
    if (months) row.querySelector(".m").prepend(el("span", { class: "seg", text: shortDate(localDay(t)) }), "\u00a0· ");
    LAST_FOUND.add(id);
    // Only what the last letter brought moves.
    if (!was.has(id)) { row.classList.add("row-in"); row.style.setProperty("--i", Math.min(fresh++, 8)); }
    // One answer: opened, with every article on it.
    if (n === 1) row.open = true;
    toRegister(row, c);
    group.append(row);
  });
  if (n) box.append(log);
  else box.append(el("p", { class: "find-none", text: "No press report read names such an incident. It does not prove that nothing happened." }), feedLink());
  grid.classList.toggle("inc-open", n === 1 || shown > first);
  more.hidden = n <= first;
  more.textContent = shown < n ? `show ${Math.min(20, n - shown)} older${n - shown > 20 ? ` of ${n - shown}` : ""}` : "show less";
  more.classList.remove("alert");
}
function moreFound() {
  const n = (state.place ? FOUND.filter((c) => clusterInPlace(c, state.place)) : FOUND).length, first = NARROW ? 5 : 4, now = SHOWN || first;
  SHOWN = now < n ? now + 20 : 0;
}
// The name of the organisation opens the incident's page in the register, for good at the same address.
function toRegister(row, c) {
  const org = row.querySelector("strong.org"), item = c.items.find((i) => REGISTER && REGISTER.has(i.id));
  if (!org || !item) return;
  const a = el("a", { class: "org", translate: "no", href: `/register/incident-${short(item)}`, title: "Its page in the register" }, ...org.childNodes);
  a.addEventListener("click", () => {
    document.querySelectorAll("a.org").forEach((x) => { x.style.viewTransitionName = ""; });
    a.style.viewTransitionName = "reg-org";
  });
  org.replaceWith(a);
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
  // The usual command types itself back.
  $("cmdline").classList.remove("back");
  void $("cmdline").offsetWidth;
  $("cmdline").classList.add("back");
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
