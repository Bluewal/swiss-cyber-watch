/* Theme: dark by default. The switch in the top bar picks dark or light; the About page also offers
   "follow device". The choice is kept in this browser only (localStorage), never sent. Loaded in <head>
   without defer, so the page is painted in the right theme from the start. */
"use strict";
(function () {
  const KEY = "scw-theme";
  const root = document.documentElement;
  const device = matchMedia("(prefers-color-scheme: light)");
  const paint = { dark: "#0A0E17", light: "#F1F3F6" };
  const meta = () => document.querySelector('meta[name="theme-color"]');
  let saved = null;
  try { saved = localStorage.getItem(KEY); } catch (e) { /* storage off: dark */ }
  const mode = () => (saved === "light" || saved === "system" ? saved : "dark");
  const wanted = () => (mode() === "system" ? (device.matches ? "light" : "dark") : mode());

  function set(theme) {
    if (theme === "light") root.dataset.theme = "light"; else delete root.dataset.theme;
    if (meta()) meta().setAttribute("content", paint[theme]);
    sync();
    document.dispatchEvent(new CustomEvent("themechange", { detail: theme }));
  }
  if (wanted() === "light") root.dataset.theme = "light";

  // Switched by the reader: the new theme opens as a circle from the switch (View Transitions, built
  // into the browser); without them, or with reduced motion, it changes at once.
  // mode: "dark" (the default, nothing kept), "light" or "system" (follow the device).
  function choose(m, from) {
    saved = m === "light" || m === "system" ? m : null;
    try { if (saved) localStorage.setItem(KEY, saved); else localStorage.removeItem(KEY); } catch (e) { /* ignore */ }
    const theme = wanted();
    if ((root.dataset.theme === "light") === (theme === "light")) { set(theme); return; }
    if (!document.startViewTransition || matchMedia("(prefers-reduced-motion: reduce)").matches || !from) { set(theme); return; }
    const r = from.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
    root.style.setProperty("--vt-x", `${x}px`);
    root.style.setProperty("--vt-y", `${y}px`);
    root.style.setProperty("--vt-r", `${Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y))}px`);
    document.startViewTransition(() => set(theme));
  }
  // "Follow device": the page changes with the device (evening, Focus).
  device.addEventListener("change", () => {
    if (mode() === "system") set(wanted());
    document.dispatchEvent(new CustomEvent("devicechange"));
  });
  // For the About page's setting.
  window.SCWTheme = { mode, choose, device: () => (device.matches ? "light" : "dark") };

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
