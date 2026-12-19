/* Theme: follows the device (light or dark) until the reader picks one with the switch; that choice is
   kept in this browser only (localStorage), never sent. Loaded in <head> without defer, so the page is
   painted in the right theme from the start. */
"use strict";
(function () {
  const KEY = "scw-theme";
  const root = document.documentElement;
  const device = matchMedia("(prefers-color-scheme: light)");
  const paint = { dark: "#0A0E17", light: "#F1F3F6" };
  const meta = () => document.querySelector('meta[name="theme-color"]');
  let saved = null;
  try { saved = localStorage.getItem(KEY); } catch (e) { /* storage off: the device decides */ }
  const wanted = () => saved === "light" || saved === "dark" ? saved : (device.matches ? "light" : "dark");

  function set(theme) {
    if (theme === "light") root.dataset.theme = "light"; else delete root.dataset.theme;
    if (meta()) meta().setAttribute("content", paint[theme]);
    sync();
    document.dispatchEvent(new CustomEvent("themechange", { detail: theme }));
  }
  if (wanted() === "light") root.dataset.theme = "light";

  // Switched by the reader: the new theme opens as a circle from the switch (View Transitions, built
  // into the browser); without them, or with reduced motion, it changes at once.
  function choose(theme, from) {
    saved = theme;
    try { localStorage.setItem(KEY, theme); } catch (e) { /* ignore */ }
    if (!document.startViewTransition || matchMedia("(prefers-reduced-motion: reduce)").matches || !from) { set(theme); return; }
    const r = from.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
    root.style.setProperty("--vt-x", `${x}px`);
    root.style.setProperty("--vt-y", `${y}px`);
    root.style.setProperty("--vt-r", `${Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y))}px`);
    document.startViewTransition(() => set(theme));
  }
  // The device changes (evening, Focus): followed as long as the reader has not picked a theme.
  device.addEventListener("change", () => { if (saved !== "light" && saved !== "dark") set(wanted()); });

  function sync() {
    const light = root.dataset.theme === "light";
    document.querySelectorAll(".theme-switch").forEach((b) => {
      b.setAttribute("aria-checked", String(light));
      b.title = light ? "Switch to dark theme" : "Switch to light theme";
    });
  }
  document.addEventListener("DOMContentLoaded", () => {
    if (meta()) meta().setAttribute("content", paint[wanted()]);
    sync();
    document.querySelectorAll(".theme-switch").forEach((b) => b.addEventListener("click", () =>
      choose(root.dataset.theme === "light" ? "dark" : "light", b)));
  });
})();
