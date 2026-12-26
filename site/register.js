// The register's page of a year: search, canton, one day. The page is complete without it.
(() => {
  const rows = [...document.querySelectorAll(".reg-month tbody tr")], find = document.querySelector(".reg-find");
  // The organisation's name slides from the list to its page, where the browser can.
  document.addEventListener("click", (e) => {
    const a = e.target.closest(".reg-month tbody th a");
    if (!a) return;
    document.querySelectorAll(".reg-month tbody th span").forEach((x) => { x.style.viewTransitionName = ""; });
    a.firstElementChild.style.viewTransitionName = "reg-org";
  });
  // Between two incidents the names differ: no slide, the new one fades in. Back to the list it may slide, if it is on the screen.
  const title = document.querySelector(".reg-org");
  if (title) {
    addEventListener("pageswap", (e) => {
      const to = e.activation?.entry?.url || "";
      title.style.viewTransitionName = /\/(register\/\d{4})?$/.test(to.split(/[?#]/)[0]) && title.getBoundingClientRect().bottom > 0 ? "" : "none";
    });
    addEventListener("pagereveal", () => { title.style.viewTransitionName = ""; });  // a page the browser kept
  }
  // Come from a search of the dashboard: the way back leads to it, not to the list of the year.
  const search = /^#find-(.+)$/.exec(location.hash), back = document.querySelector(".reg-back");
  if (search && back) {
    let word = "";
    try { word = decodeURIComponent(search[1]).slice(0, 60); } catch (e) { /* a broken link: the usual way back */ }
    if (word) {
      back.textContent = `← search: ${word}`;
      back.href = `/#find-${encodeURIComponent(word)}`;
      // The page left, as it was; its address in a new tab.
      back.addEventListener("click", (e) => { if (history.length > 1 && !e.ctrlKey && !e.metaKey && !e.shiftKey) { e.preventDefault(); history.back(); } });
      history.replaceState(null, "", location.pathname);  // the incident's own address, to share
    }
  }
  if (!find) return;
  const q = document.getElementById("reg-q"), canton = document.getElementById("reg-c"), status = document.getElementById("reg-status");
  const months = [...document.querySelectorAll(".reg-month")].map((node) => ({ node, open: node.open }));
  const fold = (s) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  let day = "", was = false;

  function apply() {
    const words = fold(q.value).split(/\s+/).filter(Boolean), on = Boolean(words.length || canton.value || day);
    let n = 0;
    for (const r of rows) {
      const ok = (!canton.value || r.dataset.c === canton.value) && (!day || r.dataset.d === day) && words.every((w) => r.dataset.s.includes(w));
      r.hidden = !ok; n += ok;
    }
    for (const { node, open } of months) {
      const left = node.querySelectorAll("tbody tr:not([hidden])").length;
      node.hidden = !left;
      if (on) node.open = true; else if (was) node.open = open;  // back to how the page opened
    }
    was = on;
    document.querySelectorAll(".reg-days button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.day === day)));
    status.textContent = on ? `${n} of ${status.dataset.all}` : "";
    document.getElementById("reg-none").hidden = n > 0;
  }

  find.addEventListener("submit", (e) => e.preventDefault());
  q.addEventListener("input", apply);
  canton.addEventListener("change", apply);
  document.querySelectorAll(".reg-days button").forEach((b) => b.addEventListener("click", () => { day = day === b.dataset.day ? "" : b.dataset.day; apply(); }));
  find.hidden = false;
  if (q.value || canton.value) apply();  // values the browser kept when coming back
})();
