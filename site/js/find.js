/* Swiss Cyber Watch: the search. The command in the header is where one types: a company, a place, a canton, a word of a
   headline. It searches the register (data/register-<year>.json), which has every incident for good, and the log and the
   map show what it finds, whatever the period picked. */
"use strict";

// The cantons under the names people type, in the country's languages and in English; their two letters work too.
const CANTONS = { AG: "aargau argovie argovia", AI: "appenzell", AR: "appenzell", BE: "bern berne berna", BL: "baselland bale campagne", BS: "basel bale basilea",
  FR: "fribourg freiburg friburgo", GE: "geneva geneve genf ginevra", GL: "glarus glaris glarona", GR: "graubunden graubuenden grisons grigioni", JU: "jura", LU: "lucerne luzern lucerna",
  NE: "neuchatel neuenburg", NW: "nidwalden nidwald", OW: "obwalden obwald", SG: "st gallen saint gall san gallo", SH: "schaffhausen schaffhouse sciaffusa", SO: "solothurn soleure soletta",
  SZ: "schwyz svitto", TG: "thurgau thurgovie turgovia", TI: "ticino tessin", UR: "uri", VD: "vaud waadt", VS: "valais wallis vallese", ZG: "zug zoug zugo", ZH: "zurich zuerich zurigo" };

// FIND: the word searched, "" when nothing is. FOUND: its incidents, the latest first. SHOWN: how many lines are out (0: the first few).
// INCIDENTS: the register, null until it is read (when the search first opens).
let FIND = "", FOUND = [], SHOWN = 0, OPEN = false, INCIDENTS = null, READING = false;

const wordsIn = (text) => fold(text).split(/[^\p{L}\p{N}]+/u).filter(Boolean);

// The register's incidents, in the shape the log and the map draw (core.js, storyOf). An article still on the page is
// taken from there: it knows its point on the map. Articles leave the page after 120 days, never the register.
async function loadIncidents() {
  const years = [];
  for (let y = new Date().getFullYear(); y >= 2026; y--) years.push(y);
  const files = (await Promise.all(years.map((y) => getJSON(`data/register-${y}.json`, null, false)))).filter(Boolean);
  if (!files.length) return;
  const here = new Map(ITEMS.map((i) => [i.id, i])), known = new Set(PLACES.map(([name]) => name));
  INCIDENTS = files.flatMap((f) => f.incidents).map((e) => {
    const old = !e.articles.some((a) => here.has(a.id));
    const items = e.articles.map((a) => here.get(a.id) || { ...a, old, cluster: e.id, swiss: true, org: e.org, town: e.place, place_seat: e.head_office, places: known.has(e.place) ? [e.place] : [] });
    const c = storyOf(items);
    // A recap names other organisations too: its headline would bring this incident for all of them.
    const text = [e.org, e.place, e.canton, CANTONS[e.canton], ...items.map((i) => (i.recap ? "" : i.title)), ...[...storyPlaces(c)].flatMap((p) => [p, PLACE_WORDS.get(p)])];
    return { ...c, id: e.id, start: Date.parse(e.start), text: ` ${wordsIn(text.filter(Boolean).join(" ")).join(" ")} ` };
  }).sort((a, b) => b.start - a.start);
  FOUND = findIncidents(FIND);
}

// A word matches the start of a word: "bern" finds Berne, not "Hubernetes". A canton's two letters are a word of their own.
function findIncidents(query) {
  const words = wordsIn(query).map((w) => (CANTONS[w.toUpperCase()] ? ` ${w} ` : ` ${w}`));
  return words.length ? (INCIDENTS || []).filter((c) => words.every((w) => c.text.includes(w))) : [];
}

// Searching folds the name and the key figures away, so the answer comes right under the command; closing brings them back.
// The window's height moves; what is below slides with it (transform only).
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
  const by = below.map((n, i) => was[i] - top(n));  // all measured, then all moved: the page is laid out once
  below.forEach((n, i) => { if (Math.abs(by[i]) > 1) n.animate([{ transform: `translateY(${by[i]}px)` }, { transform: "none" }], ease); });
}

let ANSWER = "", MAP_TIMER = 0, ASKED = "";
function search(text) {
  const query = text.trim(), was = FIND, sudo = /^sudo\b/i.test(query), body = document.body.classList;
  FIND = !sudo && query.length > 1 ? query : "";  // from two letters: one would light half the country
  FOUND = findIncidents(FIND);
  $("cmdline").classList.toggle("no", sudo);
  if (body.contains("find-open") !== OPEN || body.contains("finding") !== Boolean(FIND)) {
    refold(() => { body.toggle("find-open", OPEN); body.toggle("finding", Boolean(FIND)); });
  }
  $("find-said").textContent = sudo ? "This incident will be reported." : FIND && INCIDENTS ? `${FOUND.length || "no"} incident${FOUND.length === 1 ? "" : "s"} found` : "";
  // The same word again (Enter, a space): what is shown stays, the lines opened too.
  const asked = FIND && `${FIND} ${Boolean(INCIDENTS)} ${READING}`;
  if (asked === ASKED) return;
  ASKED = asked;
  SHOWN = 0;
  if (state.place) { state.place = null; renderFeed(ITEMS); }
  try { history.replaceState(null, "", FIND ? `#find-${encodeURIComponent(FIND)}` : location.pathname); } catch (e) { /* sandboxed frames; Safari, after 100 letters in half a minute */ }
  settle();
  if (!was !== !FIND) renderPeriods();
  renderIncidents(inPeriod(ITEMS));
  // The log answers at every letter; the map once, when the typing rests, and only if the answer changed.
  clearTimeout(MAP_TIMER);
  const answer = FIND && `:${FOUND.map((c) => c.id).join()}`;
  if (answer === ANSWER || (FIND && !INCIDENTS)) return;
  MAP_TIMER = setTimeout(() => {
    ANSWER = answer;
    MAP_SCAN = Boolean(FOUND.length) || !FIND;
    renderMap(inPeriod(ITEMS));
    // Found: a light runs once along the command, down to the answer (find.css, .found).
    if (FOUND.length) replay($("cmdline"), "found");
  }, FIND ? 280 : 0);
}
function replay(node, name) {
  node.classList.remove(name);
  void node.offsetWidth;
  node.classList.add(name);
}

// Why a line is there: the word searched, marked in the name, the place and the headline.
function markWords(node) {
  const words = wordsIn(FIND).filter((w) => w.length > 2);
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

// The line says why it is there: when neither the name, the place nor the usual headline has the word, but the headline of
// another of its articles does ("Une filiale de la Coop visée", for "vis"), that one is shown.
function explained(c) {
  const words = wordsIn(FIND), has = (text) => words.some((w) => ` ${wordsIn(text || "").join(" ")}`.includes(` ${w}`));
  const { org, town, title } = c.latest;
  if (has(org) || has(town) || has(title)) return c;
  const other = c.items.find((i) => !i.recap && has(i.title));
  return other ? { ...c, latest: other } : c;
}

/* The log while searching (js/incidents.js, renderIncidents). */
const FIRST_FOUND = NARROW ? 5 : 4;  // then twenty at a time: a canton over a year is more than a list to unroll at once
const foundHere = () => (state.place ? FOUND.filter((c) => clusterInPlace(c, state.place)) : FOUND);
let LAST_FOUND = new Set();
function renderFound(box) {
  const list = foundHere(), n = list.length, shown = Math.min(n, SHOWN || FIRST_FOUND), more = $("inc-more");
  $("find-chip").firstChild.textContent = state.place ? `${FIND} · ${state.place}` : FIND;
  $("find-chip").setAttribute("aria-label", state.place ? `Remove the ${state.place} filter` : "Clear the search");
  box.closest(".grid").classList.toggle("inc-open", n === 1 || shown > FIRST_FOUND);
  more.classList.remove("alert");
  more.hidden = n <= FIRST_FOUND;
  more.textContent = shown < n ? `show ${Math.min(20, n - shown)} older${n - shown > 20 ? ` of ${n - shown}` : ""}` : "show less";
  if (!INCIDENTS) { box.replaceChildren(el("p", { class: "find-none", text: READING ? "Reading the register…" : "The register could not be read. Please try again in a few minutes." })); return; }
  const register = el("a", { href: "/register", title: "Every incident since the collection started, kept for good", text: "the register" });
  if (!n) {
    box.replaceChildren(el("p", { class: "inc-count" }, `nothing found in the ${INCIDENTS.length} incidents of `, register),
      el("p", { class: "find-none", text: "No press report read names such an incident. It does not prove that nothing happened." }), feedLink());
    return;
  }
  const months = list[0].start - list[n - 1].start > 45 * 86400e3;  // over a long time: a heading a month, the date on the line
  const log = el("div", { class: "inc-log" }), was = LAST_FOUND;
  LAST_FOUND = new Set();
  let head = "", group = null, fresh = 0;
  for (const c of list.slice(0, shown)) {
    const date = new Date(c.start), label = months ? date.toLocaleDateString("en-GB", { month: "long", year: "numeric" }) : `${dayLabel(c.start)}${date.getFullYear() === new Date().getFullYear() ? "" : ` ${date.getFullYear()}`}`;
    if (label !== head) { head = label; group = el("div", { class: "inc-group" }); log.append(el("div", { class: "inc-day" }, el("span", { text: label })), group); }
    const row = markWords(incidentLine(explained(c), date.toISOString()));
    if (months) row.querySelector(".m").prepend(el("span", { class: "seg", text: shortDate(localDay(c.start)) }), "\u00a0· ");
    LAST_FOUND.add(c.id);
    // Only what the last letter brought moves.
    if (!was.has(c.id)) { row.classList.add("row-in"); row.style.setProperty("--i", Math.min(fresh++, 8)); }
    if (n === 1) row.open = true;  // one answer: with every article on it
    toRegister(row, c);
    group.append(row);
  }
  box.replaceChildren(el("p", { class: "inc-count" }, el("b", { text: String(n) }), el("span", { class: "k", text: "found" }), el("span", {}, ` of ${INCIDENTS.length} in `, register)), log);
}
// The name of the organisation opens the incident's page in the register, and slides there (find.css, register.css). The page
// is told the search, and has the way back to it (register.js).
function toRegister(row, c) {
  const org = row.querySelector("strong.org");
  if (!org) return;
  const a = el("a", { class: "org", translate: "no", href: `/register/incident-${c.id.slice(0, 8)}#find-${encodeURIComponent(FIND)}`, title: "Its page in the register" }, ...org.childNodes);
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

async function openFind(text = "") {
  const read = !INCIDENTS && !READING;
  OPEN = true;
  READING = READING || read;
  if (text) $("find").value = text;
  search($("find").value);
  if (!text) $("find").focus({ preventScroll: true });  // once it shows, and in the tap itself: else an iPhone keeps its keyboard down
  if (!read) return;
  await loadIncidents();
  READING = false;
  search($("find").value);
}
function closeFind() {
  const inside = document.activeElement.closest("#cmdline, .inc-panel");
  OPEN = false;
  $("find").value = "";
  search("");
  LAST_FOUND = new Set();
  if (inside) $("find-go").focus({ preventScroll: true });  // for a keyboard: where the search was opened from
  replay($("cmdline"), "back");  // the usual command types itself back
}

function bindFind() {
  const input = $("find"), open = () => openFind();
  let timer;
  if (window.matchMedia("(max-width: 600px)").matches) input.placeholder = "company, place, canton";
  $("find-go").addEventListener("click", open);
  $("find-x").addEventListener("click", closeFind);
  $("find-chip").addEventListener("click", () => (state.place ? selectPlace(null, false) : closeFind()));
  input.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(() => { if (OPEN) search(input.value); }, 120); });
  // Left empty: closed, unless a button of the search was just pressed.
  input.addEventListener("blur", () => setTimeout(() => { if (OPEN && !input.value.trim() && document.activeElement !== input) closeFind(); }, 150));
  // Enter: a phone's keyboard goes, and the whole answer shows.
  $("cmdline").addEventListener("submit", (e) => { e.preventDefault(); clearTimeout(timer); search(input.value); if (NARROW) input.blur(); });
  // Back on this page, or in this tab: Safari can bring it back with its results, but with the field emptied.
  const refill = () => setTimeout(() => { if (OPEN && FIND && !input.value) input.value = FIND; }, 60);
  window.addEventListener("pageshow", refill);
  document.addEventListener("visibilitychange", refill);
  document.addEventListener("keydown", (e) => {
    const typing = /^(INPUT|SELECT|TEXTAREA)$/.test((e.target || {}).tagName || "");
    if (e.key === "/" && !typing && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); window.scrollTo({ top: 0, behavior: REDUCED ? "auto" : "smooth" }); openFind(); }
    if (e.key === "Escape" && OPEN && (e.target === input || !typing)) closeFind();
  });
}

// A search can be shared: #find-valais.
function findFromHash() {
  const m = /^#find-(.+)$/.exec(location.hash || "");
  if (!m) return false;
  try { openFind(decodeURIComponent(m[1]).slice(0, 60)); } catch (e) { return false; }
  return true;
}
