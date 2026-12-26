/* Swiss Cyber Watch: the light, on a screen that can show brighter than white (HDR). What has just happened, already lit
   by style.css, shines a little more: an incident of the last 24 hours, its place on the map, its point in the register,
   the "new to you" notice, an older incident in today's news. Elsewhere nothing changes, and without this file nothing is missing.
   A page's own colours stop at white; a picture does not. So a small picture of the colour, 1000 nits, is laid over the
   light, cut to its shape and faint enough (FORCE) to stay about twice as bright as white: seen first, read without glare.
   It never blinks. Loaded by index.html and the register's pages. */
"use strict";
(() => {
  if (!window.matchMedia("(dynamic-range: high)").matches || !window.CSS || !CSS.supports("dynamic-range-limit", "no-limit")) return;
  const FORCE = 0.4, HALO = 0.12, DAY = 86400e3, WAIT = 60;

  function light(host, colour, opacity, style) {
    const img = document.createElement("img");
    img.src = `/hdr-${colour}.avif`; img.alt = ""; img.className = "hdr"; img.setAttribute("aria-hidden", "true");
    Object.assign(img.style, { position: "absolute", maxWidth: "none", pointerEvents: "none", opacity }, style);
    if (style.maskImage) Object.assign(img.style, { webkitMaskImage: style.maskImage, maskSize: "100% 100%", webkitMaskSize: "100% 100%" });
    if (getComputedStyle(host).position === "static") host.style.position = "relative";
    host.append(img);
  }
  // A round light and its halo: x, y its centre and d its width, in any CSS unit.
  function point(host, colour, x, y, d, force = 1) {
    for (const [k, opacity, style] of [[1, FORCE, { borderRadius: "50%" }], [3.6, HALO, { maskImage: "radial-gradient(closest-side, #000 25%, transparent)" }]]) {
      light(host, colour, opacity * force, { left: x, top: y, width: `calc(${d} * ${k})`, height: `calc(${d} * ${k})`, transform: "translate(-50%, -50%)", ...style });
    }
  }
  function frame(host, colour) {
    const w = host.offsetWidth, h = host.offsetHeight, r = Math.min(h / 2, parseFloat(getComputedStyle(host).borderTopLeftRadius) || 0);
    const line = `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}"><rect x=".5" y=".5" width="${w - 1}" height="${h - 1}" rx="${r}" fill="none" stroke="#000"/></svg>`;
    light(host, colour, FORCE, { left: "-1px", top: "-1px", width: `${w}px`, height: `${h}px`, maskImage: `url("data:image/svg+xml,${encodeURIComponent(line)}")` });
  }

  const seen = new WeakSet();
  const each = (selector, draw) => document.querySelectorAll(selector).forEach((n) => { if (!seen.has(n) && n.offsetWidth) { seen.add(n); draw(n); } });
  function lights() {
    each(".inc-row.recent .dot", (n) => point(n, "red", "50%", "50%", "7px"));
    each(".inc-row.recent .org", (n) => frame(n, "red"));
    each(".inc-still.recent .dot", (n) => point(n, "amber", "50%", "50%", "7px"));
    each(".pill.visit:not([hidden])", (n) => {
      const d = n.querySelector(".d");  // beside the dot, not in it: the dot breathes when it comes
      frame(n, "blue");
      point(n, "blue", `${d.offsetLeft + d.offsetWidth / 2}px`, `${d.offsetTop + d.offsetHeight / 2}px`, "7px");
    });
    each(".reg-days i[data-t]", (n) => { if (Date.now() - Date.parse(n.dataset.t) < DAY) point(n, "red", "50%", "50%", "7px"); });
    places();
  }

  // The map: the points are drawings (SVG), so their light is laid over it, in shares of its size. It fades with the age
  // of the incident, as the point does (js/map.js, placeFade), and comes with it, as the needle passes (--at).
  let layer = null, drawn = null;
  const ageForce = (c) => ((parseFloat(c.parentNode.style.getPropertyValue("--fade")) - 35) / 65) ** 1.5, shines = (c) => ageForce(c) > 0.05;
  function places() {
    const map = document.getElementById("map"), root = map && map.querySelector(".map-main");
    if (!root || map.classList.contains("sweep-wait")) { if (layer) layer.remove(); layer = drawn = null; return; }
    const points = [...root.querySelectorAll(".city.inc")], key = points.map((c) => `${c.getAttribute("cx")} ${c.getAttribute("cy")} ${c.getAttribute("r")} ${c.parentNode.style.getPropertyValue("--fade")}`).join("|");
    if (key === drawn && layer.isConnected) return;
    if (layer) layer.remove();
    drawn = key;
    layer = document.createElement("div");
    const { width, height } = root.viewBox.baseVal;  // as wide as the map and centred in its height, as the drawing is
    Object.assign(layer.style, { position: "absolute", left: "0", top: "50%", width: "100%", aspectRatio: `${width} / ${height}`, transform: "translateY(-50%)", pointerEvents: "none", containerType: "inline-size" });
    for (const c of points) {
      const at = (name) => Number(c.getAttribute(name)), force = ageForce(c);
      if (shines(c)) point(layer, "red", `${(at("cx") / width) * 100}%`, `${(at("cy") / height) * 100}%`, `${(at("r") * 2 / width) * 100}cqw`, force);
    }
    map.append(layer);
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const begun = map.classList.contains("sweeping") ? WAIT : Infinity;  // the turn has begun WAIT ago
    [...layer.children].forEach((img, i) => {
      const at = parseFloat(points.filter(shines)[i >> 1].parentNode.style.getPropertyValue("--at")) || 0;
      img.animate([{ opacity: 0 }, { opacity: img.style.opacity }], { duration: 300, delay: Math.max(0, at - begun), fill: "backwards", easing: "ease-out" });
    });
  }

  let waiting = 0;
  const later = () => { if (!waiting) waiting = setTimeout(() => { waiting = 0; lights(); }, WAIT); };
  new MutationObserver((changes) => { if (changes.some((c) => c.type === "attributes" || [...c.addedNodes].some((n) => n.className !== "hdr"))) later(); })
    .observe(document.querySelector("main"), { childList: true, subtree: true, attributes: true, attributeFilter: ["class", "hidden"] });
  later();
})();
