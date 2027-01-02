/* Swiss Cyber Watch: the language of the interface. French (lang/fr.js) for a browser set in French, English for all
   others; "fr" or "en" at the top, or a page written in French, changes it for good. The choice stays in the browser (scw-lang) and
   is sent nowhere. Read before the page, which waits for the French instead of showing English first; if it does not
   come, the page shows in English. */
"use strict";
(() => {
  const KEY = "scw-lang", page = document.documentElement, url = new URL(location.href), asked = url.searchParams.get("lang");
  if (page.lang === "fr") {  // a page written in French (a-propos.html, fr.html): the reader stays in French
    try { localStorage.setItem(KEY, "fr"); } catch (e) { /* storage blocked */ }
    // The dashboard (/fr): its texts are there already, those the scripts write still need the French.
    if ("live" in page.dataset) window.LANG_READY = import("/lang/fr.js").catch(() => {});
    return;
  }
  let lang = asked;
  try {
    if (asked) localStorage.setItem(KEY, asked === "fr" ? "fr" : "en");
    lang = localStorage.getItem(KEY);
  } catch (e) { /* storage blocked: for this page only */ }
  if (!lang) lang = /^fr\b/i.test(navigator.language) ? "fr" : "en";
  if (asked) {
    url.searchParams.delete("lang");
    try { history.replaceState(null, "", url.pathname + url.search + url.hash); } catch (e) { /* sandboxed frames */ }
  }
  if (lang !== "fr") return;
  if (page.dataset.fr) { location.replace(page.dataset.fr + url.hash); return; }  // this page has its own French version
  const show = () => page.classList.remove("lang-wait");
  page.classList.add("lang-wait");
  setTimeout(show, 2500);
  // main.js waits for it too: the lists are measured with the words they will show.
  window.LANG_READY = import("/lang/fr.js").then(() => { page.lang = "fr"; }).catch(() => {}).then(show);
})();
