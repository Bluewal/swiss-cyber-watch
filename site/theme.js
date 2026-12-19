/* Theme: dark by default; the reader's choice is kept in this browser only (localStorage), never sent.
   Loaded in <head> without defer so the page is painted in the right theme from the start. */
"use strict";
(function () {
  const KEY = "scw-theme";
  const root = document.documentElement;
  const meta = () => document.querySelector('meta[name="theme-color"]');
  const paint = { dark: "#0A0E17", light: "#F3F1EB" };
  let saved = null;
  try { saved = localStorage.getItem(KEY); } catch (e) { /* storage off: dark */ }
  if (saved === "light") root.dataset.theme = "light";

  function apply(theme, animate) {
    if (animate && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
      root.classList.add("theming");
      setTimeout(() => root.classList.remove("theming"), 450);
    }
    if (theme === "light") root.dataset.theme = "light"; else delete root.dataset.theme;
    try { if (theme === "light") localStorage.setItem(KEY, "light"); else localStorage.removeItem(KEY); } catch (e) { /* ignore */ }
    if (meta()) meta().setAttribute("content", paint[theme]);
    sync();
    document.dispatchEvent(new CustomEvent("themechange", { detail: theme }));
  }
  function sync() {
    const light = root.dataset.theme === "light";
    document.querySelectorAll(".theme-switch").forEach((b) => {
      b.setAttribute("aria-checked", String(light));
      b.title = light ? "Switch to dark theme" : "Switch to light theme";
    });
  }
  document.addEventListener("DOMContentLoaded", () => {
    if (meta() && root.dataset.theme === "light") meta().setAttribute("content", paint.light);
    sync();
    document.querySelectorAll(".theme-switch").forEach((b) => b.addEventListener("click", () =>
      apply(root.dataset.theme === "light" ? "dark" : "light", true)));
  });
})();
