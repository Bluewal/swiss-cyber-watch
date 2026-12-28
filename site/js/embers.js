/* Swiss Cyber Watch: the light of the map. One rule: a colour is an age. A reported incident starts almost white, then
   is red, darker and darker as the days go by. */
"use strict";

const DAY_MS = 86400e3, WAVE_MS = 1100, RING_MS = 1900;
// How strongly an incident shines, by its age in days; its colours, at the same ages: style.css, --ember-0 to --ember-6.
const COOLING = [[0, 1], [1, .95], [2, .88], [3, .8], [5, .68], [7, .58], [14, .45]];
const LIGHT = { hits: [], waves: [], at: null, opened: false, seen: false, born: null, drawn: 0, days: 0, hot: null, canvas: el("canvas", { class: "embers", "aria-hidden": "true" }),
  run: 0, asked: false, eye: null, dots: null, layers: null, rgb: null };

const cssColour = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const rgbOf = (name) => cssColour(name).slice(1).match(/../g).map((h) => parseInt(h, 16));
const paint = (rgb) => "rgb" + `(${rgb.join(" ")})`;

function emberAt(age) {
  if (!LIGHT.rgb) LIGHT.rgb = COOLING.map((_, i) => rgbOf(`--ember-${i}`));
  let i = 1;
  while (i < COOLING.length - 1 && age > COOLING[i][0]) i++;
  const [a, b] = [COOLING[i - 1], COOLING[i]], k = Math.min(1, Math.max(0, (age - a[0]) / (b[0] - a[0])));
  return { rgb: LIGHT.rgb[i - 1].map((v, j) => Math.round(v + (LIGHT.rgb[i][j] - v) * k)), heat: a[1] + (b[1] - a[1]) * k };
}

/* The country in dots, in map units. */
function mapGrid({ sx, sy, r }) { LIGHT.dots = { r, list: mapDots().dots.map(([x, y]) => ({ x: sx(x), y: sy(y) })) }; }

/* What a picture of the map needs, made once for a size: its pixels; for each dot, its plain colour, the light on it
   (red, green, blue, strength), how far a wave lifts it and pushes it. */
function mapLayers(ctx, w, h) {
  const s = Math.min(w / MAP_W, h / MAP_H), { list } = LIGHT.dots, top = rgbOf("--map-top"), low = rgbOf("--map-low"), img = ctx.createImageData(w, h);
  const row = (n) => new Float32Array(list.length * n);
  const plain = Float32Array.from({ length: list.length * 3 }, (_, i) => top[i % 3] + (low[i % 3] - top[i % 3]) * list[Math.floor(i / 3)].y / MAP_H);
  return { ctx, s, ox: (w - MAP_W * s) / 2, oy: (h - MAP_H * s) / 2, w, h, img, px: new Uint32Array(img.data.buffer), plain, light: row(4), lit: row(1),
    up: row(1), dx: row(1), dy: row(1), edge: rgbOf("--bg-elevated"), mark: rgbOf("--fg-strong") };
}
/* A round dot written straight into the pixels, soft at its edge: a thousand of them cost less than one canvas laid over
   another. x, y, r in pixels of the picture; alpha from 0 to 1. */
function stamp({ px, w, h }, x, y, r, red, green, blue, alpha) {
  const ink = blue << 16 | green << 8 | red, out = r + .5, far = out * out, near = r > .5 ? (r - .5) ** 2 : 0;
  const x0 = Math.max(0, Math.floor(x - out)), x1 = Math.min(w - 1, Math.ceil(x + out)), y1 = Math.min(h - 1, Math.ceil(y + out));
  for (let j = Math.max(0, Math.floor(y - out)); j <= y1; j++) {
    const dy = j + .5 - y, dy2 = dy * dy;
    for (let i = x0, at = j * w + x0; i <= x1; i++, at++) {
      const dx = i + .5 - x, d2 = dx * dx + dy2;
      if (d2 >= far) continue;
      const a = (d2 <= near ? 1 : out - Math.sqrt(d2)) * alpha, under = px[at], b = (under >>> 24) / 255;
      if (a > .996 || !b) { px[at] = (a * 255 + .5) << 24 | ink; continue; }
      const all = a + b * (1 - a), k = a / all, mix = (n, v) => (under >>> n & 255) * (1 - k) + v * k;
      px[at] = (all * 255 + .5) << 24 | mix(16, blue) << 16 | mix(8, green) << 8 | mix(0, red);
    }
  }
}

/* The halo of what is new, as around a flame: pale orange at the point, deeper outwards, and no edge where it ends. Its
   strength is dithered by a hair, or so slow a fade would show its steps on a dark screen. */
function halo({ px, w, h }, x, y, r, power) {
  const near = emberAt(1).rgb, deep = emberAt(3).rgb;
  for (let j = Math.max(0, Math.floor(y - r)); j < Math.min(h, y + r); j++) for (let i = Math.max(0, Math.floor(x - r)); i < Math.min(w, x + r); i++) {
    const d = Math.hypot(i + .5 - x, j + .5 - y) / r;
    if (d >= 1) continue;
    const a = Math.min(255, (1 - d) ** 2.3 * power * 255 + (i * 7 + j * 13) % 16 / 16), at = j * w + i, k = Math.min(1, d * 1.9);
    if (a < 1 || a < px[at] >>> 24) continue;  // two halos: the stronger one
    const c = (n) => near[n] + (deep[n] - near[n]) * k;
    px[at] = a << 24 | c(2) << 16 | c(1) << 8 | c(0);
  }
}

/* A thin ring over the picture, soft on both sides. */
function ring(L, x, y, r, half, rgb, alpha) {
  const out = r + half + 1, y1 = Math.min(L.h - 1, Math.ceil(y + out)), x1 = Math.min(L.w - 1, Math.ceil(x + out));
  for (let j = Math.max(0, Math.floor(y - out)); j <= y1; j++) for (let i = Math.max(0, Math.floor(x - out)); i <= x1; i++) {
    const off = Math.abs(Math.hypot(i + .5 - x, j + .5 - y) - r) / (half + .5);
    if (off < 1) stamp(L, i + .5, j + .5, .5, rgb[0], rgb[1], rgb[2], (1 - off) * alpha);
  }
}

/* An incident as it shines at this instant. When the map opens they light up one after the other, the oldest first,
   each almost white, then cooling to its age. Afterwards only what is new, less than a day, moves:
   it breathes, and a short ring of light leaves it every few seconds. */
const KINDLE_MS = 1000, SPREAD_MS = 1400, BREATH_MS = 90, ALIVE = 1, PULSE_MS = 3600, WARM = 1.8, HALO = 40;
const still = () => REDUCED || FIND || LIGHT.at !== null;
function kindled(p, now) {
  if (still()) return p.ember;
  const k = (now - LIGHT.born - p.rank * SPREAD_MS) / KINDLE_MS;  // rank: from 0, the oldest, to 1
  if (k <= 0) return { rgb: p.ember.rgb, heat: 0 };
  if (k < 1) { const e = emberAt(p.age * k * k); return { rgb: e.rgb, heat: Math.min(1, k * 5) * e.heat }; }
  return p.age > ALIVE ? p.ember : { rgb: p.ember.rgb, heat: p.ember.heat * (1 + .25 * Math.sin((now % PULSE_MS) / PULSE_MS * 2 * Math.PI)) };
}
/* What is drawn never jumps: each place glides to the light it should have, quicker to light up than to go out. */
const RISE_MS = 90, FALL_MS = 170;
function glide(p, now, dt) {
  const aim = p.ember ? kindled(p, now) : { rgb: null, heat: 0 }, on = aim.heat > 0 ? 1 : 0;
  const g = p.glow, rgb = aim.rgb || (g ? g.rgb : [0, 0, 0]);
  if (!g || REDUCED) { p.glow = { rgb, heat: aim.heat, on }; return false; }
  if (!g.on) g.rgb = rgb;
  const k = 1 - Math.exp(-dt / (aim.heat >= g.heat ? RISE_MS : FALL_MS)), to = (a, b) => (Math.abs(b - a) < .004 ? b : a + (b - a) * k);
  p.glow = { rgb: g.rgb.map((v, i) => (Math.abs(rgb[i] - v) < 1 ? rgb[i] : v + (rgb[i] - v) * k)), heat: to(g.heat, aim.heat), on: to(g.on, on) };
  return p.glow.heat !== aim.heat || p.glow.on !== on || p.glow.rgb.some((v, i) => v !== rgb[i]);
}
/* About eleven pictures a second, only while the map is on screen and something is recent enough to breathe. */
function breathe() {
  clearTimeout(LIGHT.breath);
  if (still() || !LIGHT.seen || document.hidden || !LIGHT.hits.some((p) => p.ember && p.age <= ALIVE)) return;
  LIGHT.breath = setTimeout(askLight, BREATH_MS);
}
document.addEventListener("visibilitychange", () => { if (!document.hidden) askLight(); });
if ("IntersectionObserver" in window) new IntersectionObserver((es) => { LIGHT.seen = es[es.length - 1].isIntersecting; if (LIGHT.seen) askLight(); }).observe(LIGHT.canvas);

/* The dots ride the waves: larger as they come closer, smaller as they sink, pushed the way the wave goes. SWELL: the shape
   of a wave, a crest then a dip, by distance. */
const RIDE = 4.2;
const SWELL = Float32Array.from({ length: 129 }, (_, i) => { const u = i / 20 - 4; return Math.exp(-u * u * 1.4) - .35 * Math.exp(-((u + 1.9) ** 2)); });
const within = (v, most) => Math.max(-most, Math.min(most, v));
function drawLight() {
  LIGHT.asked = false;
  const cv = LIGHT.canvas, dpr = Math.min(2, window.devicePixelRatio || 1), w = Math.round(cv.clientWidth * dpr), h = Math.round(cv.clientHeight * dpr);
  if (!cv.isConnected || !w || !h) return;
  if (!LIGHT.layers || LIGHT.layers.w !== w || LIGHT.layers.h !== h) { cv.width = w; cv.height = h; LIGHT.layers = mapLayers(cv.getContext("2d"), w, h); }
  const L = LIGHT.layers, { light, lit } = L, { list, r: size } = LIGHT.dots, now = performance.now(), hot = LIGHT.hot, dt = Math.min(34, now - LIGHT.drawn);
  let moving = false;
  LIGHT.drawn = now;
  for (const a of [L.px, light, lit, L.up, L.dx, L.dy]) a.fill(0);
  // Where two lights meet, their colours mix, each for its share: no edge between them.
  const add = (n, v, rgb) => {
    const i = n * 4, share = v / (lit[n] += v);
    for (let j = 0; j < 3; j++) light[i + j] += (rgb[j] - light[i + j]) * share;
    light[i + 3] += (1 - light[i + 3]) * v;
  };
  const over = (n, v, rgb) => { const i = n * 4; if (v > light[i + 3]) { light[i] = rgb[0]; light[i + 1] = rgb[1]; light[i + 2] = rgb[2]; light[i + 3] = v; } };
  // A place sends a wave as it lights up on opening; then, while it is new, a short ring every few seconds.
  if (!still()) for (const p of LIGHT.hits) {
    const lit = now - LIGHT.born - p.rank * SPREAD_MS;
    if (lit < 0 || lit >= KINDLE_MS || p.answered) continue;
    p.answered = true;
    LIGHT.waves.push({ x: p.x, y: p.y, dist: p.dist, t: now, soft: .9 });
  }
  const beat = Math.floor(now / PULSE_MS);
  if (!still() && now - LIGHT.born > KINDLE_MS + SPREAD_MS) for (const p of LIGHT.hits) if (p.ember && p.age <= ALIVE && p.beat !== beat) {
    if (p.beat !== undefined) LIGHT.waves.push({ x: p.x, y: p.y, dist: p.dist, t: now, soft: .75, flat: true, reach: 22 });
    p.beat = beat;
  }
  const far = (p) => hot && !hot.includes(p.name);  // an incident is pointed at: the other places step back
  for (const p of LIGHT.hits) {
    if (glide(p, now, dt)) moving = true;
    const { rgb, heat } = p.glow;
    if (!heat) continue;
    const reach = p.reach * (.75 + .6 * heat), power = Math.min(1, heat) * (far(p) ? .25 : 1);
    // What is new is white at its heart only: on the blue dots white turns grey, so its light on them is orange.
    const cast = p.age < WARM ? emberAt(WARM).rgb : rgb;
    for (const n of p.near) if (n.dist < reach) add(n.n, (1 - n.dist / reach) ** 1.4 * power, cast);
  }
  LIGHT.waves = LIGHT.waves.filter((v) => now - v.t < (v.flat ? RING_MS : WAVE_MS));
  // Every place sends its own wave. Where two cross, the brighter one passes in front: that gives them their relief.
  for (const v of LIGHT.waves) {
    const k = Math.max(0, now - v.t) / (v.flat ? RING_MS : WAVE_MS), front = 12 + (v.reach || 118) * (1 - (1 - k) ** 2), power = (v.soft || .95) * (1 - k), { rgb } = emberAt(k * 2.4);
    for (let n = 0; n < list.length; n++) {
      const u = (v.dist[n] - front) / 15;
      if (u > 2.4 || u < -4) continue;
      over(n, (1 - Math.abs(u)) * power, rgb);
      if (v.flat) continue;  // the ring of what is new, which comes back by itself, is only light
      // The dots ride the others: up and outwards on the crest, a little down behind it.
      const up = power * SWELL[Math.round((u + 4) * 20)], push = up * RIDE / (v.dist[n] || 1);
      L.up[n] += up; L.dx[n] += (list[n].x - v.x) * push; L.dy[n] += (list[n].y - v.y) * push;
    }
  }
  const put = (x, y, r, [red, green, blue], alpha = 1) => stamp(L, L.ox + x * L.s, L.oy + y * L.s, r * L.s, red, green, blue, alpha), ink = [0, 0, 0];
  // Less than a day old: a halo of its own, behind the dots, so it shows even at the edge of the country (Geneva).
  for (const p of LIGHT.hits) if (p.ember && p.age <= ALIVE && p.glow.on)
    halo(L, L.ox + p.x * L.s, L.oy + p.y * L.s, HALO * L.s, .74 * Math.min(1.25, p.glow.heat) * p.glow.on * (far(p) ? .3 : 1));
  for (let n = 0; n < list.length; n++) {
    const a = light[n * 4 + 3];
    for (let j = 0; j < 3; j++) ink[j] = L.plain[n * 3 + j] + (light[n * 4 + j] - L.plain[n * 3 + j]) * a;
    put(list[n].x + within(L.dx[n], 6), list[n].y + within(L.dy[n], 6), size * (1 + .42 * Math.max(-.45, Math.min(1.1, L.up[n]))), ink);
  }
  // The ring of what is new, in the air too: at the edge of the country there are few dots to carry it.
  for (const v of LIGHT.waves) if (v.flat) {
    const k = Math.max(0, now - v.t) / RING_MS;
    ring(L, L.ox + v.x * L.s, L.oy + v.y * L.s, (9 + v.reach * (1 - (1 - k) ** 2)) * L.s, 1.1 * L.s, emberAt(1).rgb, .95 * (1 - k) ** 1.2);
  }
  // The places themselves: an edge in the panel's colour, so the point stays round over the dots, and a ring.
  for (const p of LIGHT.hits) {
    const { rgb, on } = p.glow;
    if (!on) continue;
    const named = (hot && hot.includes(p.name)) || state.place === p.name, r = p.size * (named ? 1.35 : 1) * (.55 + .45 * on), line = named ? .9 : .6, alpha = on * (far(p) ? .35 : 1);
    put(p.x, p.y, r + 2 + line, named ? L.mark : rgb, alpha);
    put(p.x, p.y, r + 2 - line, L.edge, alpha);
    put(p.x, p.y, r - .4, rgb, alpha);
  }
  L.ctx.putImageData(L.img, 0, 0);
  if (moving || LIGHT.waves.length || now - LIGHT.born < KINDLE_MS + SPREAD_MS) askLight();
  else breathe();
}
function askLight() { if (!LIGHT.asked) { LIGHT.asked = true; requestAnimationFrame(drawLight); } }

/* A place answers with a wave through the dots: an incident reaching its day, a live update, a link opened. */
function strike(names) {
  if (REDUCED) return;
  const t = performance.now(), just = new Set(LIGHT.waves.filter((v) => t - v.t < 300).map((v) => v.dist));
  for (const p of LIGHT.hits) if (names.has(p.name) && !just.has(p.dist)) LIGHT.waves.push({ x: p.x, y: p.y, dist: p.dist, t });
  askLight();
}

/* The moment shown: the one the opening has reached, else now. */
const shownAt = () => LIGHT.at === null ? Date.now() : LIGHT.at;

function lightMap(waves) {
  const t = shownAt(), struck = new Set();
  for (const p of LIGHT.hits) {
    const last = p.starts.reduce((a, b) => (b <= t && b > a ? b : a), 0);
    if (waves && last > p.last) struck.add(p.name);
    if (!last !== !p.last || p.ember === undefined) p.g.classList.toggle("yet", !last);
    p.last = last;
    p.age = (t - last) / DAY_MS;
    // A search lights its answer, old or new.
    p.ember = !last ? null : FIND ? { rgb: emberAt(p.age).rgb, heat: 1 } : emberAt(p.age);
  }
  if (struck.size) strike(struck);
  askLight();
}

/* The opening: the map from a moment of the period up to now, each incident lighting up on its day. */
function playFrom(from, ms) {
  const t0 = performance.now(), end = Date.now(), step = (t) => {
    const k = Math.min(1, Math.max(0, (t - t0) / ms));
    LIGHT.at = k === 1 ? null : from + (end - from) * (1 - Math.cos(Math.PI * k)) / 2;  // leaves gently, arrives gently
    lightMap(true);
    if (k < 1) LIGHT.run = requestAnimationFrame(step);
  };
  LIGHT.run = requestAnimationFrame(step);
}

/* What moves by itself, once per page, as the map comes into view: the whole period on a first visit; then only what
   came since the last one (SEEN, core.js). Nothing new, or the marks turned off: the map is simply there. */
function openingFrom(from) {
  if (LIGHT.opened || REDUCED || FIND || state.place || state.incDay || SEEN.off || !("IntersectionObserver" in window)) return null;
  if (SEEN.first) return from;
  const fresh = new Set(clusters(ITEMS.filter((i) => i.swiss)).filter((c) => (storyStatus(c) || {}).kind === "new").map((c) => c.items[0].cluster));
  const starts = LIGHT.hits.flatMap((p) => p.starts.filter((_, i) => fresh.has(p.ids[i]))).filter((s) => s >= from);
  return starts.length ? Math.max(from, Math.min(...starts) - DAY_MS / 4) : null;
}

function setLight(box, hits) {
  cancelAnimationFrame(LIGHT.run);
  if (LIGHT.eye) LIGHT.eye.disconnect();
  LIGHT.at = null; LIGHT.hot = null; LIGHT.waves = [];
  LIGHT.hits = hits;
  for (const p of hits) {
    p.last = 0;
    p.dist = Float32Array.from(LIGHT.dots.list, (d) => Math.hypot(d.x - p.x, d.y - p.y));
    p.near = LIGHT.dots.list.map((_, n) => ({ n, dist: p.dist[n] })).filter((n) => n.dist < p.reach * 1.35);
  }
  const end = Date.now(), from = Math.max(end - state.days * DAY_MS, coverageStart() || 0);
  const start = hits.some((p) => p.starts.some((t) => t >= from)) ? openingFrom(from) : null;
  // The embers light up on opening and at each change of period; a live update leaves them as they are.
  const anew = LIGHT.days !== state.days;
  LIGHT.days = state.days;
  [...hits].sort((a, b) => Math.max(...a.starts) - Math.max(...b.starts)).forEach((p, i) => { p.rank = i / Math.max(1, hits.length - 1); });
  if (!anew || start !== null) LIGHT.born = -1e9;
  else if (LIGHT.opened || !("IntersectionObserver" in window)) LIGHT.born = performance.now();
  else { LIGHT.born = Infinity; whenSeen(box, () => { LIGHT.born = performance.now(); askLight(); }); }
  if (start === null) { lightMap(false); return; }
  LIGHT.at = start;
  lightMap(false);
  whenSeen(box, () => playFrom(start, 1200 + 1400 * (end - start) / (end - from)));
}
function whenSeen(box, then) {
  LIGHT.eye = new IntersectionObserver((es) => {
    if (!es.some((e) => e.isIntersecting)) return;
    LIGHT.eye.disconnect();
    LIGHT.opened = true;
    then();
  }, { threshold: .4 });
  LIGHT.eye.observe(box);
}
if ("ResizeObserver" in window) new ResizeObserver(askLight).observe(LIGHT.canvas);
