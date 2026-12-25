// About page: turn "new to you" off or on. Off forgets which incidents were seen (localStorage "scw-seen", "scw-feed", "scw-claim", "scw-shown")
// and stops recording them; on lets the dashboard record them again.
(() => {
  const btn = document.getElementById("visit-toggle"), state = document.getElementById("visit-state");
  if (!btn) return;
  const KEY = "scw-seen", OFF = "scw-new-off";
  const show = () => {
    let off;
    try { off = localStorage.getItem(OFF) === "1"; } catch (e) { btn.hidden = true; state.textContent = "Your browser blocks storage: nothing is kept."; return; }
    btn.textContent = off ? "Turn on \u201cnew to you\u201d" : "Turn off \u201cnew to you\u201d";
    state.textContent = off ? "Off: nothing is kept about what you have seen." : "On.";
    btn.hidden = false;
  };
  btn.addEventListener("click", () => {
    try {
      if (localStorage.getItem(OFF) === "1") localStorage.removeItem(OFF);
      else { localStorage.setItem(OFF, "1"); localStorage.removeItem(KEY); localStorage.removeItem("scw-feed"); localStorage.removeItem("scw-claim"); localStorage.removeItem("scw-shown"); }
    } catch (e) { /* blocked */ }
    show();
  });
  show();
})();

// The light theme was removed on 19.12.2026: forget a choice a reader had kept.
try { localStorage.removeItem("scw-theme"); } catch (e) { /* storage off */ }
