/* Swiss Cyber Watch: the light of the map. One rule: a colour is an age. A reported incident starts almost white, then
   cools, orange, red, dim, as the days go by; the line under the map is that scale, and slides through the period. */
"use strict";

const DAY_MS = 86400e3, WAVE_MS = 1100;
// How strongly an incident shines, by its age in days; its colours, at the same ages: style.css, --ember-0 to --ember-6.
const COOLING = [[0, 1], [1, .95], [2, .88], [3, .8], [5, .68], [7, .58], [14, .45]];
const LIGHT = { hits: [], waves: [], at: null, auto: false, opened: false, seen: false, born: null, drawn: 0, days: 0, sweep: null, front: null, hot: null, canvas: el("canvas", { class: "embers", "aria-hidden": "true" }),
  bar: el("div", { class: "tl" }), run: 0, gliding: false, asked: false, eye: null, dots: null, layers: null, rgb: null };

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

/* The country in dots, in map units: x, y, and the pixel each has in the small picture of the light. */
function mapGrid({ sx, sy, r }) {
  const { dots, cols, rows, step } = mapDots();
  LIGHT.dots = { cols, rows, r, list: dots.map(([x, y, col, row]) => ({ x: sx(x), y: sy(y), px: col + row * cols })) };
  const first = dots[0], at = LIGHT.dots.list[0], w = sx(first[0] + step) - at.x, h = sy(first[1] - step) - at.y;
  LIGHT.dots.box = [at.x - (first[2] + .5) * w, at.y - (first[3] + .5) * h, cols * w, rows * h];
}

/* What stays the same whatever is lit, drawn once for a size: the plain dots, lit from above; the shape of the dots. */
function mapLayers(w, h) {
  const s = Math.min(w / MAP_W, h / MAP_H), ox = (w - MAP_W * s) / 2, oy = (h - MAP_H * s) / 2, { list, r, cols, rows, box } = LIGHT.dots;
  const layer = (width, height, opts) => { const c = document.createElement("canvas"); c.width = width; c.height = height; return c.getContext("2d", opts); };
  const round = (ctx, size, fill) => {
    ctx.fillStyle = fill;
    ctx.beginPath();
    for (const d of list) { ctx.moveTo(ox + d.x * s + size, oy + d.y * s); ctx.arc(ox + d.x * s, oy + d.y * s, size, 0, 2 * Math.PI); }
    ctx.fill();
  };
  const plain = layer(w, h), shape = layer(w, h), light = layer(cols, rows, { willReadFrequently: true });
  const sky = plain.createLinearGradient(0, oy, 0, h - oy);
  sky.addColorStop(0, cssColour("--map-top")); sky.addColorStop(1, cssColour("--map-low"));
  round(plain, r * s, sky);
  round(shape, r * s * 1.1, "black");
  return { s, ox, oy, w, h, plain: plain.canvas, shape: shape.canvas, light, img: light.createImageData(cols, rows), lit: new Float32Array(cols * rows),
    box: [ox + box[0] * s, oy + box[1] * s, box[2] * s, box[3] * s], edge: cssColour("--bg-elevated"), mark: cssColour("--fg-strong"), watch: rgbOf("--map-watch"), top: rgbOf("--map-top"), low: rgbOf("--map-low"),
    up: new Float32Array(list.length), dx: new Float32Array(list.length), dy: new Float32Array(list.length) };
}

/* An incident as it shines at this instant. When the map opens they light up one after the other, the oldest first,
   each almost white, then cooling to its age. Afterwards the recent ones, three days at most, breathe like embers. */
const KINDLE_MS = 1000, SPREAD_MS = 1400, BREATH_MS = 90, ALIVE = 3;
const still = () => REDUCED || FIND || LIGHT.at !== null;
function kindled(p, now) {
  const e = shining(p, now), up = watchAt(p.x + p.y * WATCH_LEAN);
  if (!up || !e.heat || still()) return e;
  return { rgb: emberAt(p.age * (1 - .85 * up)).rgb, heat: Math.min(1.25, e.heat + .4 * up) };
}
function shining(p, now) {
  if (still()) return p.ember;
  const k = (now - LIGHT.born - p.rank * SPREAD_MS) / KINDLE_MS;  // rank: from 0, the oldest, to 1
  if (k <= 0) return { rgb: p.ember.rgb, heat: 0 };
  if (k < 1) { const e = emberAt(p.age * k * k); return { rgb: e.rgb, heat: Math.min(1, k * 5) * e.heat }; }
  return p.age > ALIVE ? p.ember : { rgb: p.ember.rgb, heat: p.ember.heat * (1 + .2 * Math.sin(now / 900 + p.x)) };
}
/* The map keeps watch, on a quiet week too: now and then a soft light crosses the country, from west to east, in the
   colour of the dots, a little brighter. An incident on its way flares up and answers with a wave,
   then cools again. */
const WATCH_EVERY = 16000, WATCH_MS = 4600, WATCH_LEAN = .3, WATCH_TAIL = 130;
function watchAt(x) {
  if (LIGHT.front === null) return 0;
  const behind = LIGHT.front - x;
  return behind < 0 ? Math.max(0, 1 + behind / 26) : Math.max(0, 1 - behind / WATCH_TAIL) ** 2;
}
function keepWatch(wait = WATCH_EVERY) {
  clearTimeout(LIGHT.watch);
  if (REDUCED) return;
  LIGHT.watch = setTimeout(() => {
    if (LIGHT.seen && !document.hidden && !still() && !LIGHT.hot && !LIGHT.waves.length) { LIGHT.sweep = performance.now(); askLight(); }
    keepWatch();
  }, wait);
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

/* The dots a wave lifts, and only those, are taken out of the picture and drawn again one by one: larger as they come
   closer, smaller as they sink, pushed the way the wave goes. SWELL: the shape of a wave, a crest then a dip, by distance. */
const RIDE = 4.2, SWELL_MIN = .04;
const SWELL = Float32Array.from({ length: 129 }, (_, i) => { const u = i / 20 - 4; return Math.exp(-u * u * 1.4) - .35 * Math.exp(-((u + 1.9) ** 2)); });
const within = (v, most) => Math.max(-most, Math.min(most, v));
function ride(ctx, L, out) {
  const { list, r } = LIGHT.dots, { s, ox, oy, up, top, low } = L, hole = Math.ceil(r * s * 2.3), moved = [];
  for (let n = 0; n < list.length; n++) {
    if (Math.abs(up[n]) < SWELL_MIN) continue;
    moved.push(n);
    ctx.clearRect(Math.round(ox + list[n].x * s - hole / 2), Math.round(oy + list[n].y * s - hole / 2), hole, hole);
  }
  let ink = "";
  for (const n of moved) {
    const d = list[n], i = d.px * 4, a = out[i + 3] / 255, k = Math.min(1, d.y / MAP_H);
    const mix = (j) => { const plain = top[j] + (low[j] - top[j]) * k; return Math.round((plain + (out[i + j] - plain) * a) / 4) * 4; };
    const own = paint([mix(0), mix(1), mix(2)]);
    if (own !== ink) ctx.fillStyle = ink = own;
    ctx.beginPath();
    ctx.arc(ox + (d.x + within(L.dx[n], 6)) * s, oy + (d.y + within(L.dy[n], 6)) * s, r * s * (1 + .42 * Math.max(-.45, Math.min(1.1, up[n]))), 0, 2 * Math.PI);
    ctx.fill();
  }
}

/* The light is a tiny picture, one pixel per dot, enlarged then cut to the shape of the dots: the same cost, a few
   copies, whether one place is lit or thirty. */
function drawLight() {
  LIGHT.asked = false;
  const cv = LIGHT.canvas, dpr = Math.min(2, window.devicePixelRatio || 1), w = Math.round(cv.clientWidth * dpr), h = Math.round(cv.clientHeight * dpr);
  if (!cv.isConnected || !w || !h) return;
  if (!LIGHT.layers || LIGHT.layers.w !== w || LIGHT.layers.h !== h) { LIGHT.layers = mapLayers(w, h); cv.width = w; cv.height = h; }
  const L = LIGHT.layers, out = L.img.data, lit = L.lit, now = performance.now(), hot = LIGHT.hot, dt = Math.min(34, now - LIGHT.drawn);
  let moving = false;
  LIGHT.drawn = now;
  out.fill(0); lit.fill(0); L.up.fill(0); L.dx.fill(0); L.dy.fill(0);
  const gone = LIGHT.sweep === null ? 1 : (now - LIGHT.sweep) / WATCH_MS;
  if (gone >= 1) LIGHT.sweep = null;
  LIGHT.front = gone >= 1 ? null : -30 + gone * (MAP_W + MAP_H * WATCH_LEAN + WATCH_TAIL + 30);
  // Where two lights meet, their colours mix, each for its share: no edge between them.
  const add = (px, v, rgb) => {
    const i = px * 4, share = v / (lit[px] += v);
    for (let j = 0; j < 3; j++) out[i + j] += (rgb[j] - out[i + j]) * share;
    out[i + 3] += (255 - out[i + 3]) * v;
  };
  // A place answers when it lights up on opening, then each time the watch passes over it.
  const answer = (p, sign, soft) => { if (p.answered !== sign) { p.answered = sign; LIGHT.waves.push({ x: p.x, y: p.y, dist: p.dist, t: now, soft }); } };
  if (!still()) for (const p of LIGHT.hits) {
    const lit = now - LIGHT.born - p.rank * SPREAD_MS;
    if (lit >= 0 && lit < KINDLE_MS) answer(p, "lit", .9);
    else if (LIGHT.front !== null && LIGHT.front >= p.x + p.y * WATCH_LEAN) answer(p, LIGHT.sweep, .7);
  }
  const far = (p) => hot && !hot.includes(p.name);  // an incident is pointed at: the other places step back
  for (const p of LIGHT.hits) {
    if (glide(p, now, dt)) moving = true;
    const { rgb, heat } = p.glow;
    if (!heat) continue;
    const reach = p.reach * (.75 + .6 * heat), power = Math.min(1, heat) * (far(p) ? .25 : 1);
    for (const n of p.near) if (n.dist < reach) add(n.px, (1 - n.dist / reach) ** 1.4 * power, rgb);
  }
  LIGHT.waves = LIGHT.waves.filter((v) => now - v.t < WAVE_MS);
  // Every place sends its own wave. Where two cross, the brighter one passes in front: that gives them their relief.
  for (const v of LIGHT.waves) {
    const k = Math.max(0, now - v.t) / WAVE_MS, front = 12 + 118 * (1 - (1 - k) ** 2), power = (v.soft || .95) * (1 - k), { rgb } = emberAt(k * 2.4), { list } = LIGHT.dots;
    for (let n = 0; n < list.length; n++) {
      const u = (v.dist[n] - front) / 15;
      if (u > 2.4 || u < -4) continue;
      // The dots ride it: up and outwards on the crest, a little down behind it.
      const up = power * SWELL[Math.round((u + 4) * 20)], push = up * RIDE / (v.dist[n] || 1);
      L.up[n] += up; L.dx[n] += (list[n].x - v.x) * push; L.dy[n] += (list[n].y - v.y) * push;
      const i = list[n].px * 4, a = (1 - Math.abs(u)) * power * 255;
      if (a > out[i + 3]) { out[i] = rgb[0]; out[i + 1] = rgb[1]; out[i + 2] = rgb[2]; out[i + 3] = a; }
    }
  }
  if (LIGHT.front !== null) LIGHT.dots.list.forEach((d, n) => {
    const x = d.x + d.y * WATCH_LEAN, w = watchAt(x), a = w * .62 * 255, i = d.px * 4;
    if (!w) return;
    const up = .5 * Math.exp(-(((LIGHT.front - x) / 24) ** 2));
    L.up[n] += up; L.dx[n] += up * RIDE;
    if (a > out[i + 3]) { out[i] = L.watch[0]; out[i + 1] = L.watch[1]; out[i + 2] = L.watch[2]; out[i + 3] = a; }
  });
  L.light.putImageData(L.img, 0, 0);
  const ctx = cv.getContext("2d");
  ctx.imageSmoothingEnabled = false;
  ctx.globalCompositeOperation = "copy";
  ctx.drawImage(L.light.canvas, ...L.box);
  ctx.globalCompositeOperation = "destination-in";
  ctx.drawImage(L.shape, 0, 0);
  ctx.globalCompositeOperation = "destination-over";
  ctx.drawImage(L.plain, 0, 0);
  ctx.globalCompositeOperation = "source-over";
  if (LIGHT.waves.length || LIGHT.front !== null) ride(ctx, L, out);
  // The places themselves: an edge in the panel's colour, so the point stays round over the dots, and a ring.
  const disc = (p, r, fill) => { ctx.fillStyle = fill; ctx.beginPath(); ctx.arc(L.ox + p.x * L.s, L.oy + p.y * L.s, r * L.s, 0, 2 * Math.PI); ctx.fill(); };
  for (const p of LIGHT.hits) {
    const { rgb, on } = p.glow;
    if (!on) continue;
    const named = (hot && hot.includes(p.name)) || state.place === p.name, r = p.size * (named ? 1.35 : 1) * (.55 + .45 * on);
    ctx.globalAlpha = on * (far(p) ? .35 : 1);
    disc(p, r + 2, L.edge);
    ctx.strokeStyle = named ? L.mark : paint(rgb);
    ctx.lineWidth = (named ? 1.8 : 1.2) * L.s;
    ctx.stroke();
    disc(p, r - .4, paint(rgb));
  }
  ctx.globalAlpha = 1;
  if (moving || LIGHT.sweep !== null || LIGHT.waves.length || now - LIGHT.born < KINDLE_MS + SPREAD_MS) askLight();
  else breathe();
}
function askLight() { if (!LIGHT.asked) { LIGHT.asked = true; requestAnimationFrame(drawLight); } }

/* A place answers with a wave through the dots: an incident reaching its day, a live update, a link opened. */
function strike(names) {
  if (REDUCED) return;
  const t = performance.now(), just = new Set(LIGHT.waves.filter((v) => t - v.t < 300).map((v) => v.dist));  // sliding back and forth
  for (const p of LIGHT.hits) if (names.has(p.name) && !just.has(p.dist)) LIGHT.waves.push({ x: p.x, y: p.y, dist: p.dist, t });
  askLight();
}

/* The moment shown: the one chosen on the line, else now. */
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

/* The line of time: the period up to now, a mark for each incident. Its trail is the scale of the colours. Drawn, as the
   map is, and moved by a pointer or the keyboard: the browser's own slider was laid out and painted again at each step,
   which cost more than all the light of the map. */
const TIME_PAD = 10, TIME_H = 44;
function timeLine(box) {
  const end = Date.now(), from = Math.max(end - state.days * DAY_MS, coverageStart() || 0), span = end - from, { bar } = LIGHT;
  const starts = LIGHT.hits.flatMap((p) => p.starts).filter((s) => s >= from);
  if (!starts.length || FIND) { bar.remove(); LIGHT.redraw = null; return null; }
  const cv = el("canvas", { "aria-hidden": "true" }), when = el("span", { class: "tl-when" }), back = el("button", { type: "button", class: "tl-now", text: "back to now" });
  const line = el("div", { class: "tl-line", role: "slider", tabindex: "0", "aria-label": "Go back in time on the map", "aria-valuemin": "0", "aria-valuemax": "100" }, cv);
  const inks = { track: cssColour("--track"), mark: cssColour("--fg-strong"), ring: cssColour("--blue"), scale: COOLING.map(([d]) => [d * DAY_MS / span, paint(emberAt(d).rgb)]) };
  let at = 1, size = "", said = "", held = false, grip = 0;
  const draw = () => {
    const dpr = Math.min(2, window.devicePixelRatio || 1), full = line.clientWidth + 2 * TIME_PAD, w = full - 2 * TIME_PAD, y = TIME_H / 2, x = TIME_PAD + at * w;
    if (w <= 0) return;
    if (size !== `${full} ${dpr}`) { size = `${full} ${dpr}`; cv.width = Math.round(full * dpr); cv.height = TIME_H * dpr; }
    const c = cv.getContext("2d"), bit = (a, b, top, h, ink) => { c.fillStyle = ink; c.fillRect(a, top, b - a, h); };
    c.setTransform(dpr, 0, 0, dpr, 0, 0);
    c.clearRect(0, 0, full, TIME_H);
    bit(TIME_PAD, TIME_PAD + w, y - 1.5, 3, inks.track);
    const trail = c.createLinearGradient(x, 0, x - w, 0);
    for (const [k, ink] of inks.scale) if (k <= 1) trail.addColorStop(k, ink);
    bit(TIME_PAD, x, y - 1.5, 3, trail);
    for (const s of starts) { const m = TIME_PAD + (s - from) / span * w; bit(m - .75, m + .75, y - 6.5, 13, inks.mark); }
    for (const [r, ink] of [[7.5 + 2 * grip, inks.ring], [4.5 + grip, inks.mark]]) { c.fillStyle = ink; c.beginPath(); c.arc(x, y, r, 0, 2 * Math.PI); c.fill(); }
  };
  const say = () => {
    const live = LIGHT.at === null, t = shownAt();
    const text = live ? `slide the ${state.days === 7 ? "week" : "days"} \u2194`
      : `${new Date(t).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" })} · ${starts.filter((s) => s <= t).length} on the map`;
    if (said === text) return;
    said = text;
    when.textContent = text;
    bar.classList.toggle("past", !live && !LIGHT.auto);
    line.setAttribute("aria-valuenow", String(Math.round(at * 100)));
    line.setAttribute("aria-valuetext", live ? "now" : text);
  };
  const go = (v, waves = !REDUCED) => {
    at = Math.min(1, Math.max(0, v));
    LIGHT.at = at === 1 ? null : from + span * at;
    lightMap(waves); draw(); say();
    document.body.classList.add("sliding");  // what pulses elsewhere rests meanwhile (style.css)
    clearTimeout(LIGHT.rest);
    LIGHT.rest = setTimeout(() => document.body.classList.remove("sliding"), 400);
  };
  const play = (a, ms) => {
    const t0 = performance.now(), step = (t) => {
      const k = Math.min(1, Math.max(0, (t - t0) / ms));
      if (k === 1) LIGHT.auto = false;
      go(k === 1 ? 1 : a + (1 - a) * (1 - Math.cos(Math.PI * k)) / 2);  // leaves gently, arrives gently
      if (k < 1) LIGHT.run = requestAnimationFrame(step);
    };
    cancelAnimationFrame(LIGHT.run);
    LIGHT.run = requestAnimationFrame(step);
  };
  // The point glides to where it is sent, one light a picture however many moves come: softly after a click or a key,
  // then close behind the finger that holds it.
  let to = 1, since = 0, last = 0;
  const step = (t) => {
    const dt = Math.min(34, Math.max(0, t - last)), k = 1 - Math.exp(-dt / (28 + 70 * Math.exp((since - t) / 180)));
    last = t;
    at += (to - at) * k;
    grip += (Number(held) - grip) * (1 - Math.exp(-dt / 70));
    if (Math.abs(to - at) < .0006) at = to;
    if (Math.abs(held - grip) < .02) grip = Number(held);
    go(at);
    if (at !== to || grip !== Number(held)) LIGHT.run = requestAnimationFrame(step);
    else LIGHT.gliding = false;
  };
  const move = () => {
    if (LIGHT.gliding) return;
    cancelAnimationFrame(LIGHT.run);
    LIGHT.gliding = true; last = performance.now();
    LIGHT.run = requestAnimationFrame(step);
  };
  const slide = (v) => {
    LIGHT.auto = false; LIGHT.opened = true;
    to = Math.min(1, Math.max(0, v));
    if (REDUCED) go(to); else move();
  };
  let left = 0, wide = 1;
  const follow = (e) => { const v = (e.clientX - left) / wide; slide(v > .992 ? 1 : v); };
  line.addEventListener("pointerdown", (e) => {
    if (e.button) return;
    ({ left, width: wide } = line.getBoundingClientRect());
    line.setPointerCapture(e.pointerId);
    held = true; since = performance.now();
    follow(e);
  });
  line.addEventListener("pointermove", (e) => { if (line.hasPointerCapture(e.pointerId)) follow(e); });
  line.addEventListener("lostpointercapture", () => { held = false; if (!REDUCED && !LIGHT.auto) { if (!LIGHT.gliding) to = at; move(); } });
  line.addEventListener("keydown", (e) => {
    const at = to, day = DAY_MS / 4 / span, v = { ArrowLeft: at - day, ArrowDown: at - day, ArrowRight: at + day, ArrowUp: at + day, PageDown: at - 4 * day, PageUp: at + 4 * day, Home: 0, End: 1 }[e.key];
    if (v === undefined) return;
    e.preventDefault();
    since = performance.now();
    slide(v);
  });
  back.addEventListener("click", () => { line.focus({ preventScroll: true }); LIGHT.gliding = false; to = 1; if (REDUCED) go(1); else play(at, 700 + 900 * (1 - at)); });
  bar.replaceChildren(el("div", { class: "tl-head" }, when, back), line,
    el("div", { class: "tl-ends" }, el("span", { text: shortDate(localDay(from)) }), el("span", { text: "now" })));
  box.after(bar);
  LIGHT.redraw = draw;
  LIGHT.slide = slide;
  draw(); say();
  return { from, span, play, go };
}

/* What moves by itself, once per page, as the map comes into view: the whole period on a first visit; then only what
   came since the last one (SEEN, core.js). Nothing new, or the marks turned off: the map is simply there. */
function openingFrom(from) {
  if (LIGHT.opened || REDUCED || FIND || state.place || SEEN.off || !("IntersectionObserver" in window)) return null;
  if (SEEN.first) return from;
  const fresh = new Set(clusters(ITEMS.filter((i) => i.swiss)).filter((c) => (storyStatus(c) || {}).kind === "new").map((c) => c.items[0].cluster));
  const starts = LIGHT.hits.flatMap((p) => p.starts.filter((_, i) => fresh.has(p.ids[i]))).filter((s) => s >= from);
  return starts.length ? Math.max(from, Math.min(...starts) - DAY_MS / 4) : null;
}

function setLight(box, hits) {
  cancelAnimationFrame(LIGHT.run);
  if (LIGHT.eye) LIGHT.eye.disconnect();
  LIGHT.at = null; LIGHT.auto = false; LIGHT.gliding = false; LIGHT.hot = null; LIGHT.waves = [];
  LIGHT.hits = hits;
  keepWatch(7000);  // once the opening is over
  for (const p of hits) {
    p.last = 0;
    p.dist = Float32Array.from(LIGHT.dots.list, (d) => Math.hypot(d.x - p.x, d.y - p.y));
    p.near = LIGHT.dots.list.map((d, n) => ({ px: d.px, dist: p.dist[n] })).filter((n) => n.dist < p.reach * 1.35);
  }
  const line = timeLine(box), start = line && openingFrom(line.from);
  // The embers light up on opening and at each change of period; a live update leaves them as they are.
  const anew = LIGHT.days !== state.days;
  LIGHT.days = state.days;
  [...hits].sort((a, b) => Math.max(...a.starts) - Math.max(...b.starts)).forEach((p, i) => { p.rank = i / Math.max(1, hits.length - 1); });
  if (!anew || start !== null) LIGHT.born = -1e9;
  else if (LIGHT.opened || !("IntersectionObserver" in window)) LIGHT.born = performance.now();
  else { LIGHT.born = Infinity; whenSeen(box, () => { LIGHT.born = performance.now(); askLight(); }); }
  if (start === null) { lightMap(false); return; }
  LIGHT.auto = true;
  const a = Math.min(.999, (start - line.from) / line.span);
  line.go(a, false);
  whenSeen(box, () => line.play(a, 1200 + 1400 * (1 - a)));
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
if ("ResizeObserver" in window) new ResizeObserver(() => { askLight(); if (LIGHT.redraw) LIGHT.redraw(); }).observe(LIGHT.canvas);
