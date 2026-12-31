/* Swiss Cyber Watch: the language of the interface. English, or French (lang/fr.js) for those who ask for it: "fr" at the
   top, or the address /?lang=fr. The choice stays in the browser (scw-lang) and is sent nowhere. Read before the page,
   which waits for the French instead of showing English first; if it does not come, the page shows in English. */
"use strict";
(() => {
  const KEY = "scw-lang", url = new URL(location.href), asked = url.searchParams.get("lang");
  let lang = asked;
  try {
    if (asked === "fr") localStorage.setItem(KEY, "fr");
    else if (asked) localStorage.removeItem(KEY);
    lang = localStorage.getItem(KEY);
  } catch (e) { /* storage blocked: for this page only */ }
  if (asked) {
    url.searchParams.delete("lang");
    try { history.replaceState(null, "", url.pathname + url.search + url.hash); } catch (e) { /* sandboxed frames */ }
  }
  if (lang !== "fr") return;
  const page = document.documentElement, show = () => page.classList.remove("lang-wait");
  page.classList.add("lang-wait");
  setTimeout(show, 2500);
  import("/lang/fr.js").then(() => { page.lang = "fr"; }).catch(() => {}).then(show);
})();
