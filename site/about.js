// About page: turn "new since your previous visit" off or on. Off forgets the time of the previous visit
// (localStorage "scw-visit") and stops recording it; on lets the dashboard record it again.
(() => {
  const btn = document.getElementById("visit-toggle"), state = document.getElementById("visit-state");
  if (!btn) return;
  const KEY = "scw-visit", OFF = "scw-new-off";
  const show = () => {
    let off;
    try { off = localStorage.getItem(OFF) === "1"; } catch (e) { btn.hidden = true; state.textContent = "Your browser blocks storage: nothing is kept."; return; }
    btn.textContent = off ? "Turn on \u201cnew since your previous visit\u201d" : "Turn off \u201cnew since your previous visit\u201d";
    state.textContent = off ? "Off: no visit time is kept." : "On.";
    btn.hidden = false;
  };
  btn.addEventListener("click", () => {
    try {
      if (localStorage.getItem(OFF) === "1") localStorage.removeItem(OFF);
      else { localStorage.setItem(OFF, "1"); localStorage.removeItem(KEY); }
    } catch (e) { /* blocked */ }
    show();
  });
  show();
})();

// About page: appearance. Dark is the default; light, or follow the device (theme.js does the work).
(() => {
  const group = document.querySelector(".theme-pref .seg-ctl");
  if (!group || !window.SCWTheme) return;
  const note = document.getElementById("device-state");
  const show = () => {
    group.querySelectorAll("button").forEach((b) => {
      const on = b.dataset.mode === window.SCWTheme.mode();
      b.classList.toggle("active", on);
      b.setAttribute("aria-checked", String(on));
    });
    // What the device asks for, so "follow device" can be seen to work even when it changes nothing.
    if (note) note.textContent = `your device: ${window.SCWTheme.device()}`;
  };
  group.querySelectorAll("button").forEach((b) => b.addEventListener("click", () => { window.SCWTheme.choose(b.dataset.mode, b); show(); }));
  document.addEventListener("themechange", show);
  document.addEventListener("devicechange", show);
  show();
})();
