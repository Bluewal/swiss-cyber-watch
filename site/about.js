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

// The light theme was removed on 19.12.2026: forget a choice a reader had kept.
try { localStorage.removeItem("scw-theme"); } catch (e) { /* storage off */ }
