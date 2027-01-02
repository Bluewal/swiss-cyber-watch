// The register's page of a year: a month or another year, search, canton, type of attack, one day. The page is complete without it.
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
  const q = document.getElementById("reg-q"), canton = document.getElementById("reg-c"), type = document.getElementById("reg-k"), status = document.getElementById("reg-status");
  const months = [...document.querySelectorAll(".reg-month")].map((node) => ({ node, open: node.open }));
  const fold = (s) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  // The period: this year or one of its months, kept in the address (#2026-12) so that it can be shared; another year is its own page.
  const period = document.getElementById("reg-p"), YEAR = location.pathname.slice(-4), others = document.querySelector(".reg-years");
  let day = "", was = false, month = "";

  function setPeriod(value) {
    month = value === YEAR ? "" : value;
    period.value = value;
    if (!day.startsWith(month)) day = "";
    document.querySelectorAll(".reg-fig").forEach((f) => { f.hidden = f.dataset.p !== value; });
    // The counts of the two lists are those of the period; what it does not have leaves them.
    const inside = rows.filter((r) => r.dataset.d.startsWith(month));
    for (const [list, key] of [[canton, "c"], [type, "k"]]) {
      for (const o of list.querySelectorAll("option[data-name]")) {
        const n = inside.filter((r) => r.dataset[key] === o.value).length;
        o.textContent = `${o.dataset.name} (${n})`;
        o.hidden = o.disabled = !n;
      }
      if (list.selectedOptions[0]?.disabled) list.value = "";
    }
    apply();
  }
  const asked = () => { const m = location.hash.slice(1); return [...period.options].some((o) => o.value === m) && m.startsWith(`${YEAR}-`) ? m : YEAR; };

  function apply() {
    const words = fold(q.value).split(/\s+/).filter(Boolean), on = Boolean(words.length || canton.value || type.value || day || month);
    let n = 0, all = 0;
    for (const r of rows) {
      const inside = r.dataset.d.startsWith(month);
      const ok = inside && (!canton.value || r.dataset.c === canton.value) && (!type.value || r.dataset.k === type.value) && (!day || r.dataset.d === day) && words.every((w) => r.dataset.s.includes(w));
      r.hidden = !ok; n += ok; all += inside;
    }
    for (const { node, open } of months) {
      const left = node.querySelectorAll("tbody tr:not([hidden])").length;
      node.hidden = !left;
      if (on) node.open = true; else if (was) node.open = open;  // back to how the page opened
    }
    was = on;
    document.querySelectorAll(".reg-days button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.day === day)));
    status.textContent = on && n < all ? `${n} of ${all}` : "";
    document.getElementById("reg-none").hidden = n > 0;
  }

  find.addEventListener("submit", (e) => e.preventDefault());
  q.addEventListener("input", apply);
  canton.addEventListener("change", apply);
  type.addEventListener("change", apply);
  document.querySelectorAll(".reg-days button").forEach((b) => b.addEventListener("click", () => { day = day === b.dataset.day ? "" : b.dataset.day; apply(); }));
  period.addEventListener("change", () => {
    const value = period.value;
    if (!value.startsWith(YEAR)) { location.href = `/register/${value.slice(0, 4)}${value.length > 4 ? `#${value}` : ""}`; return; }
    history.replaceState(null, "", value === YEAR ? location.pathname : `#${value}`);
    setPeriod(value);
  });
  addEventListener("hashchange", () => setPeriod(asked()));
  addEventListener("pageshow", (e) => { if (e.persisted) period.value = month || YEAR; });  // back from another year
  find.hidden = false;
  if (others) others.hidden = true;  // the selector has them
  setPeriod(asked());
})();
