/* Swiss Cyber Watch: the panels below: charts, web attacks, mandatory reports, stories per day, ransomware, the feed, sources, the OFCS alert, render(). */
"use strict";

/* The frame of a bar chart, shared by its parts below: size, scale, steps. */
function chartFrame(container, series, opts) {
  // Drawn at the container's real width so axis text is never stretched.
  const W = Math.max(180, Math.round(container.clientWidth || 600)), H = Math.round(container.clientHeight) || opts.height || 150;
  const padL = opts.padL || 26, padB = 18, padT = 6;
  const total = series.map((s) => s.values.reduce((a, v) => a + v.value, 0));
  // Counts: whole steps, at least 4. Shares (opts.unit): a round step such as 0.25 or 0.5.
  // opts.round: round steps for larger counts (25, 50, 75), not a quarter of the highest one (21, 42, 63).
  const round = opts.unit || opts.round;
  const step = round ? niceStep(Math.max(...total, 1e-6) / 4) : Math.ceil(Math.max(4, ...total) / 4);
  // Shares: only as many gridlines as the highest value needs (1.28 % stops at 1.5 %, not 2 %), so the
  // line fills the chart. Counts keep four steps.
  const ticks = round ? Math.max(2, Math.ceil(Math.max(...total, 1e-6) / step - 1e-9)) : 4;
  return { W, H, padL, padB, padT, step, ticks, nice: step * ticks, slot: (W - padL) / series.length,
    root: svg("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H }) };
}

function withTip(node, text) {
  const tip = svg("title");
  tip.textContent = text;
  node.append(tip);
  return node;
}

function chartText(text, attrs) {
  const t = svg("text", attrs);
  t.textContent = text;
  return t;
}

/* The horizontal lines and their values. */
function chartGrid({ root, W, H, padL, padB, padT, step, ticks }, unit) {
  for (let i = 0; i <= ticks; i++) {
    const y = padT + (H - padT - padB) * (1 - i / ticks);
    root.append(svg("line", { x1: padL, x2: W, y1: y, y2: y, class: "gridline" }));
    root.append(chartText(unit ? `${+(step * i).toFixed(2)}${unit}` : String(step * i),
      { x: padL - 6, y: y + 3, "text-anchor": "end", class: "axis" }));
  }
}

/* A level across the chart (the usual value, the unusual threshold), with its label as a tooltip. */
function chartLevel({ W, H, padL, padB, padT, nice }, level, cls) {
  const y = padT + (H - padT - padB) * (1 - Math.min(level.value, nice) / nice);
  return withTip(svg("line", { x1: padL, x2: W, y1: y, y2: y, class: cls }), level.label);
}

/* Days before collection started: shaded and labelled, so nobody reads them as a trend.
   A shaded zone (no frame, which read as the chart's border) and a marker where collection starts. */
function chartPartial({ root, H, padL, padB, padT, slot }, days, of) {
  const pw = days * slot;
  root.append(svg("rect", { x: padL, y: padT, width: pw, height: H - padT - padB, class: "partial" }));
  if (days < of) root.append(svg("line", { x1: padL + pw, x2: padL + pw, y1: padT, y2: H - padB, class: "partial-edge" }));
  // The label inside the shaded zone only: the long one where it fits, a short one in a single narrow
  // column (7 days: one day before the start), none below that.
  const label = pw > 250 ? "incomplete · collection starts here →" : pw > 84 ? "incomplete →" : "";
  if (label) root.append(chartText(label, { x: padL + pw - 6, y: padT + 14, "text-anchor": "end", class: "partial-label" }));
}

/* The bars, stacked, and the dates under them: [{bars, y}], the bars of each column and where they end. */
function chartBars({ root, W, H, padL, padB, padT, nice, slot }, series, labels) {
  const bw = Math.max(1, slot * 0.72);
  // No more date labels than the width can hold (about 56 px each), so they never overlap on a phone.
  const fit = Math.max(2, Math.floor((W - padL) / 56));
  const every = Math.ceil(series.length / Math.min(labels || 8, fit));
  return series.map((s, idx) => {
    const x = padL + idx * slot + (slot - bw) / 2, bars = [];
    let y = H - padB;
    for (const v of s.values) {
      if (!v.value) continue;
      const h = ((H - padT - padB) * v.value) / nice;
      y -= h;
      const r = withTip(svg("rect", { x, y, width: bw, height: h, rx: 1.5, fill: v.color, class: v.glow ? "bar lit" : "bar" }), v.tip || `${s.label}: ${v.value} ${v.key}`);
      if (v.glow) r.style.setProperty("--c", v.glow);
      r.style.animationDelay = `${Math.round((idx / series.length) * 240)}ms`;  // one sweep, whatever the number of bars
      // A lit bar goes under the others: its light must not tint the bar beside it.
      root.insertBefore(r, v.glow ? root.querySelector("rect.bar") : null);
      bars.push(r);
    }
    if (idx % every === 0) {
      // The last date never runs past the chart: half its width (6 px a letter) is kept on its right.
      const text = s.short || s.label, mid = Math.min(x + bw / 2, W - text.length * 3);
      root.append(chartText(text, { x: mid, y: H - 4, "text-anchor": "middle", class: "axis" }));
    }
    return { bars, y };
  });
}

/* Unusual days (bars in red): a soft band behind each run, with its dates on top. */
function chartOddBands({ root, W, H, padL, padB, padT, slot }, series, cols) {
  const tops = series.map((s, idx) => ({ x: padL + idx * slot + slot / 2, y: cols[idx].y, v: s.values[0] }));
  let run = [];
  const flush = () => {
    if (run.length) {
      const x0 = run[0].x - slot / 2, x1 = run[run.length - 1].x + slot / 2;
      root.insertBefore(svg("rect", { x: x0, y: padT, width: x1 - x0, height: H - padT - padB, class: "odd-band" }), root.firstChild.nextSibling);
      const a = run[0].v.day, b = run[run.length - 1].v.day, sameMonth = a.slice(0, 7) === b.slice(0, 7);
      root.append(chartText(a === b ? shortDate(a) : sameMonth ? `${Number(a.slice(8))}–${shortDate(b)}` : `${shortDate(a)} – ${shortDate(b)}`,
        { x: Math.min(W - 30, Math.max(padL + 30, (x0 + x1) / 2)), y: Math.max(padT + 10, Math.min(...run.map((p) => p.y)) - 6),
          "text-anchor": "middle", class: "odd-label" }));
    }
    run = [];
  };
  tops.forEach((p) => { if (p.v.color === C.crit) run.push(p); else flush(); });
  flush();
}

/* A mouse over the chart: the day under it stays bright, the others step back (style.css, .focusing).
   The same numbers as before, in the same tooltips. */
function chartFocus({ root, W, padL, slot }, cols) {
  let focused = -1;
  const mark = (idx, on) => { if (cols[idx]) cols[idx].bars.forEach((r) => r.classList.toggle("on-focus", on)); };
  const focus = (idx) => {
    if (idx === focused) return;
    mark(focused, false);
    focused = idx;
    root.classList.toggle("focusing", idx >= 0);
    mark(idx, true);
  };
  root.addEventListener("pointermove", (e) => {
    if (e.pointerType === "touch") return;
    const box = root.getBoundingClientRect(), x = ((e.clientX - box.left) / box.width) * W;
    const idx = Math.floor((x - padL) / slot);
    focus(x >= padL && cols[idx] && cols[idx].bars.length ? idx : -1);
  });
  root.addEventListener("pointerleave", () => focus(-1));
}

/* One invisible target per day, full height: easier to hit than a thin bar. On a keyboard the chart is one stop
   (the newest day), and the arrow keys, Home and End go from day to day. */
function chartTargets({ root, H, padL, padB, padT, slot }, series, onPick) {
  const hits = [];
  series.forEach((s, idx) => {
    const hit = withTip(svg("rect", { x: padL + idx * slot, y: padT, width: slot, height: H - padT - padB, class: "hit",
      tabindex: idx === series.length - 1 ? "0" : "-1", role: "button", "aria-label": s.pickLabel || s.label }), s.pickLabel || s.label);
    hit.addEventListener("click", () => onPick(s));
    hit.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onPick(s); return; }
      const to = { ArrowLeft: idx - 1, ArrowRight: idx + 1, Home: 0, End: hits.length - 1 }[e.key];
      if (!hits[to]) return;
      e.preventDefault();
      hit.setAttribute("tabindex", "-1");
      hits[to].setAttribute("tabindex", "0");
      hits[to].focus();
    });
    hits.push(hit);
    root.append(hit);
  });
}

/* series: [{label, values: [{key, value, color}]}], stacked. */
function barChart(container, series, opts) {
  container.replaceChildren();
  const frame = chartFrame(container, series, opts);
  chartGrid(frame, opts.unit);
  if (opts.partial) chartPartial(frame, opts.partial, series.length);
  const cols = chartBars(frame, series, opts.labels);
  if (opts.oddBands) chartOddBands(frame, series, cols);
  // The reference level (e.g. the usual value), dashed over the bars.
  if (opts.baseline) frame.root.append(chartLevel(frame, opts.baseline, "baseline"));
  // The level above which a day counts as unusual: a thin dotted red line, only when it fits the scale
  // (a quiet period keeps its own scale instead of being squashed under a line nobody reaches).
  if (opts.threshold && opts.threshold.value <= frame.nice) frame.root.append(chartLevel(frame, opts.threshold, "threshold"));
  chartFocus(frame, cols);
  if (opts.onPick) chartTargets(frame, series, opts.onPick);
  container.append(frame.root);
}

function ordinal(n) {
  const s = n % 100 >= 11 && n % 100 <= 13 ? "th" : ({ 1: "st", 2: "nd", 3: "rd" })[n % 10] || "th";
  return `${n}${s}`;
}

function niceStep(x) {
  const p = 10 ** Math.floor(Math.log10(x)), m = x / p;
  return (m <= 1 ? 1 : m <= 2 ? 2 : m <= 2.5 ? 2.5 : m <= 5 ? 5 : 10) * p;
}

/* Cloudflare Radar: Switzerland's share of the web attacks Cloudflare mitigated worldwide, per day.
   A share of a total, not a count; the target is the billing country of the site under attack. */
function renderRadar() {
  const box = $("radar-chart");
  document.querySelectorAll("#radar-pick button").forEach((b) => {
    const on = Number(b.dataset.span) === state.radar;
    b.classList.toggle("active", on);
    b.setAttribute("aria-pressed", String(on));
  });
  slidePicks();
  const daily = (RADAR && RADAR.daily) || {};
  const days = Object.keys(daily).sort();
  if (!days.length) {
    box.replaceChildren(el("p", { class: "empty", text: "No data yet." }));
    return;
  }
  const last = days[days.length - 1];
  // Usual level: the median over the whole stored history (up to 90 days). A day above twice that
  // level is marked as unusual.
  const shares = days.map((d) => daily[d].share).sort((a, b) => a - b);
  const typical = shares[Math.floor(shares.length / 2)];
  const unusual = (v) => typical > 0 && v > 2 * typical;
  const series = [];
  for (let i = state.radar - 1; i >= 0; i--) {
    const key = new Date(Date.parse(last) - i * 86400e3).toISOString().slice(0, 10);
    const row = daily[key];
    const share = row ? row.share : 0;
    series.push({
      key, label: shortDate(key), short: shortDate(key),
      pickLabel: (row ? `${shortDate(key)}: ${row.rank ? `rank ${row.rank}` : "not in the top 100"} · ${share.toFixed(2)} %`
                      + (unusual(share) ? " · unusual" : "") : `${shortDate(key)}: no data`) + " · click to see the news around this day",
      values: [{ key: "share", day: key, value: share, color: unusual(share) ? C.crit : C.blue, glow: unusual(share) ? C.crit : null,
        tip: row ? `${shortDate(key)}: ${row.rank ? `rank ${row.rank}` : "not in the top 100"} · ${share.toFixed(2)} % of mitigated web attacks`
                   + (unusual(share) ? ` · unusual (over twice the typical ${typical.toFixed(2)} %)` : "")
                 : `${shortDate(key)}: no data` }],
    });
  }
  const now = days.filter((d) => Date.parse(last) - Date.parse(d) < state.radar * 86400e3);
  // The rank reads better than a share: it leads, the share follows.
  const rankOf = (keys) => {
    const r = keys.map((k) => daily[k].rank).filter(Boolean).sort((a, b) => a - b);
    return r.length ? r[Math.floor(r.length / 2)] : null;
  };
  const rank = rankOf(now);
  const odd = now.filter((k) => unusual(daily[k].share)).length;
  $("radar-odd").hidden = !odd;  // the red, explained only when there is some
  // The answer first, in words, above the chart: the bars of a quiet week look alike, so the chart alone
  // does not say whether anything happened. Rank, then the verdict for the period.
  const head = $("radar-head");
  if (head) {
    head.replaceChildren(
      el("b", { class: "rank", text: rank ? ordinal(rank) : "–" }),
      rank ? el("span", {}, " most targeted", el("span", { class: "wide", text: " country" })) : el("span", { text: " outside the top 100" }),
      el("span", { class: `verdict ${odd ? "odd" : "calm"}`,
        text: odd ? `${odd} unusual ${odd > 1 ? "days" : "day"}` : "no unusual day" }));
  }
  // Drawn last: the lines above it decide the height it fills.
  // One bar per day: the chart is read day by day (unusual days in red, a click shows that day's news).
  barChart(box, series, { height: 190, labels: 10, unit: " %", padL: 40, oddBands: true,
    baseline: { value: typical, label: `typical level: ${typical.toFixed(2)} % (90-day median)` },
    threshold: { value: 2 * typical, label: `unusual above ${(2 * typical).toFixed(2)} % (twice the 90-day median)` },
    onPick: (s) => pickDay(s.key) });
}

/* The attacks critical infrastructure must report to the OFCS by law: whole months only, the month under way is not
   over. {key: "2026-11", month: "November", n, before: the same month a year earlier}, or null. */
const writeMonth = { long: dateWriter({ month: "long", timeZone: "UTC" }), short: dateWriter({ month: "short", timeZone: "UTC" }) };
const reportMonth = (key, style) => writeMonth[style](new Date(`${key}-15T12:00:00Z`));
function reportMonths() {
  const months = (REPORTS && REPORTS.months) || {}, now = new Date(dataTime()).toISOString().slice(0, 7);
  return Object.keys(months).filter((k) => k < now).sort().slice(-13).map((key) => ({ key, n: months[key] }));
}
function latestReports() {
  const last = reportMonths().pop();
  if (!last) return null;
  const year = Number(last.key.slice(0, 4)), before = REPORTS.months[`${year - 1}${last.key.slice(4)}`];
  return { ...last, year, month: reportMonth(last.key, "long"), before };
}

// The usual level of the reports: the median of the months shown.
const usualMonth = (months) => months.map((m) => m.n).sort((a, b) => a - b)[Math.floor(months.length / 2)];

function renderReports() {
  const last = latestReports();
  if (!last) { $("reports-chart").replaceChildren(el("p", { class: "empty", text: "No data yet." })); return; }
  // A month over twice the usual level (the median of the months shown) is lit, the rule of the web attacks, and the
  // panel says so; else the same month a year earlier.
  const months = reportMonths(), usual = usualMonth(months), odd = last.n > 2 * usual;
  $("reports-head").replaceChildren(el("b", { class: "rank", text: String(last.n) }), el("span", { text: `in ${last.month}` }),
    odd ? el("span", { class: "verdict", text: `unusual · typical ${usual}` })
      : last.before == null ? null : el("span", { class: "verdict", text: `${last.before} a year earlier` }));
  // One line, not a list: the site is about the incidents of the press. The types are published for the whole year.
  const total = Object.keys(REPORTS.months).filter((k) => k.startsWith(`${last.year}-`) && k <= last.key).reduce((sum, k) => sum + REPORTS.months[k], 0);
  const types = (REPORTS.types || {})[last.year] || [], vague = (t) => /^(other|unknown)$/i.test(t.name);
  const rest = types.filter(vague).reduce((sum, t) => sum + t.percent, 0);
  // "DDoS" as written, "Credential Theft" in lower case.
  const name = (t) => (/^[A-Z][a-z]+( [A-Za-z][a-z]+)*$/.test(t.name) ? t.name.toLowerCase() : t.name);
  const parts = types.filter((t) => !vague(t)).map((t) => [name(t), t.percent]);
  if (rest) parts.push(["other or unknown", rest]);
  // A type and its share never part at the end of a line; the shares stand out, so the line is scanned, not read.
  $("reports-types").replaceChildren(el("b", { text: `${total} in ${last.year}` }),
    ...parts.map(([label, share]) => el("span", {}, `${label} `, el("b", { text: `${share} %` }))));
  barChart($("reports-chart"), months.map(({ key, n }, i) => {
    const short = reportMonth(key, "short");
    return { label: `${reportMonth(key, "long")} ${key.slice(0, 4)}`, short: i === 0 || key.endsWith("-01") ? `${short} ${key.slice(2, 4)}` : short,
      values: [{ key: "reports", value: n, color: i === months.length - 1 ? "var(--fg-strong)" : C.dim, glow: n > 2 * usual ? "color-mix(in srgb, var(--fg-strong) 60%, transparent)" : null,
        tip: `${reportMonth(key, "long")} ${key.slice(0, 4)}: ${n} reports${n > 2 * usual ? ` · unusual (over twice the typical ${usual})` : ""}` }] };
  }), { height: 190, labels: 13, padL: 30, round: true });
}

function renderDaily() {
  // Swiss-related stories since the collection started (90 days at most), on the day of their first article.
  const byDay = new Map();
  const starts = storyStarts((i) => i.swiss);
  const oldest = dataTime() - 90 * 86400e3, start = coverageStart(), since = Math.max(oldest, start || oldest);
  $("daily-since").textContent = since > oldest ? `since ${shortDate(localDay(since))}` : "90 days";
  for (const c of clusters(ITEMS.filter((i) => i.swiss))) {
    const begun = starts.get(c.items[0].cluster);
    if (begun < since) continue;  // a continuing story: counted on the day it began, before the period
    const day = localDay(begun);
    const row = byDay.get(day) || { incident: 0, other: 0 };
    row[c.latest.category === "incident" ? "incident" : "other"]++;
    byDay.set(day, row);
  }
  // One bar per day; past six weeks one per week (blocks of 7 days ending today): more bars of a few pixels on
  // counts of 0 to 15 only make a nervous comb.
  const span = dataTime() - since > 42 * 86400e3 ? 7 : 1;
  const weekly = span > 1;
  $("h-daily").textContent = weekly ? "Stories per week" : "Stories per day";
  $("daily-unit").textContent = weekly ? "By week, 7-day blocks ending today. " : "";
  $("daily-chart").setAttribute("aria-label", weekly ? "Cyber stories per week" : "Cyber stories per day");
  const series = [];
  // The period is a rolling window (like the figures): it reaches into the day it starts, so that day
  // has its bar too, or the chart would miss the stories begun early in the window.
  const all = localDays(since, dataTime()), nDays = all.length;
  for (let end = 0; end < nDays; end += span) {  // offsets in days back from the data's day, newest block first
    const first = Math.min(nDays - 1, end + span - 1);  // the oldest block may be shorter
    const days = all.slice(nDays - 1 - first, nDays - end);
    const row = { incident: 0, other: 0 };
    for (const key of days) { const r = byDay.get(key); if (r) { row.incident += r.incident; row.other += r.other; } }
    const from = days[0], to = days[days.length - 1];
    series.unshift({
      key: to,
      label: weekly ? `${shortDate(from)} – ${shortDate(to)}` : shortDate(to),
      // A week: every day, by its weekday ("Mon 14"), as a week is thought of.
      short: weekly ? shortDate(from) : all.length <= 14 ? weekdayDate(to) : shortDate(to),
      values: [
        { key: "other stories", value: row.other, color: C.blue },
        { key: "incidents", value: row.incident, color: C.crit },
      ],
    });
  }
  barChart($("daily-chart"), series, { height: 150, labels: series.length <= 14 ? Math.min(series.length, 8) : 10 });
}

// Weeks of claims over twice the median week (and at least 5): an unusual stretch, as the Radar's days.
function unusualWeeks(weekly) {
  const counts = weekly.map((w) => w.count).sort((a, b) => a - b), n = counts.length;
  const median = n ? (n % 2 ? counts[(n - 1) / 2] : (counts[n / 2 - 1] + counts[n / 2]) / 2) : 0;
  return { median, odd: weekly.map((w) => w.count >= 5 && w.count > 2 * median) };
}

// Claims of the last 24 hours: marked in the list, the same for every reader (the map's rule for incidents). What is
// new to one reader is the pill at the top (renderClaimBand).
const CLAIM_FRESH_MS = 24 * 3600e3, CLAIM_NEWS_MS = 2 * CLAIM_FRESH_MS;
const freshClaim = (c) => Date.now() - Date.parse(c.at) <= CLAIM_FRESH_MS;

// The pill at the top, for the claims new to this reader: one time is kept, the latest claim already seen (its own
// time, not the visit's). Seen: half an hour after the pill was on screen (core.js, SHOWN_KEY), or followed. First
// visit, or a browser that keeps nothing: the claims of the last two days. It says what was claimed (its sector; the group is in the panel),
// known before the press writes, and never a name.
let forgetClaims = () => {};
function renderClaimBand() {
  const pill = $("p-claim"), latest = ((STATS.ransomware || {}).latest_claims || []);
  forgetClaims();
  pill.hidden = true;
  if (!latest.length) return;
  let n = latest.filter((c) => Date.now() - Date.parse(c.at) <= CLAIM_NEWS_MS).length;
  const seen = () => { try { if (localStorage.getItem(SEEN_OFF_KEY) !== "1") localStorage.setItem(CLAIM_KEY, latest[0].at); } catch (e) { /* blocked */ } };
  try {
    const [shown] = shownBefore("claims");
    let last = localStorage.getItem(CLAIM_KEY);
    if (shown && (last === null || shown > last)) localStorage.setItem(CLAIM_KEY, last = shown);  // never back to an older one
    if (last !== null) n = latest.filter((c) => c.at > last).length;
    else if (!n) seen();
  } catch (e) { /* blocked */ }
  if (!n) return;
  $("p-claim-text").textContent = (latest[0].sector || "sector not given") + (n > 1 ? ` +${n - 1}` : "");
  $("p-claim-when").textContent = ago(latest[0].at);
  pill.hidden = false;
  pill.classList.remove("read");
  pill.onclick = (e) => { e.preventDefault(); seen(); pill.classList.add("read"); 
    if (NARROW) $("rw-right-head").scrollIntoView({ behavior: REDUCED ? "auto" : "smooth", block: "start" });  // the claims themselves
    else goTo("h-rw"); };
  forgetClaims = onceRead(pill, () => setShown("claims", [latest[0].at]));
}

// A dash separates the parts of "#:~:text=": written out in full inside one.
const textPart = (s) => encodeURIComponent(s).replace(/-/g, "%2D");
function renderRansomware() {
  const rw = STATS.ransomware;
  const chart = $("rw-chart");
  if (!rw) { chart.replaceChildren(el("p", { class: "empty", text: "No data yet." })); return; }
  const { median, odd } = unusualWeeks(rw.weekly);
  barChart(chart, rw.weekly.map((w, k) => ({
    label: `Week of ${shortDate(w.week)}${odd[k] ? " · unusual" : ""}`, short: shortDate(w.week),
    values: [{ key: "claims", value: w.count, color: odd[k] ? C.crit : C.warn }],
  })), { height: 150, labels: 7 });

  $("rw-odd").hidden = !odd.some(Boolean);  // the red, explained as long as a week of it is shown

  // The alert: the last weeks are unusual. How many claims, the usual week, and the group behind most of
  // them (with its profile), when one group posted at least 40 % of them.
  const alert = $("rw-alert");
  let k = odd.length;
  while (k > 0 && odd[k - 1]) k--;
  const recent = rw.weekly.slice(k);
  alert.hidden = !recent.length;
  if (recent.length) {
    const total = recent.reduce((sum, w) => sum + w.count, 0), groups = new Map();
    // The groups are known for the weeks of the last 30 days: the share is said of those weeks' claims only.
    const known = recent.filter((w) => w.groups), knownTotal = known.reduce((sum, w) => sum + w.count, 0);
    for (const w of known) for (const [g, n] of Object.entries(w.groups)) groups.set(g, (groups.get(g) || 0) + n);
    const [top, count] = [...groups.entries()].sort((a, b) => b[1] - a[1])[0] || [];
    const span = recent.length === 1 ? "this week" : `in ${recent.length} weeks`;
    // Factual and short: the rule, the claims, the median week, the leading group's count (named from 40 %).
    alert.replaceChildren(el("span", { class: "ping-inline inc", "aria-hidden": "true" }), el("b", { text: `Over 2× the median (${Math.round(median)}/week): ` }),
      `${total} claims ${span}`,
      ...(top && count / knownTotal >= 0.4 ? [` · ${count}${knownTotal === total ? "" : " in 30 days"} by `,
        el("a", { class: "g", href: `https://www.ransomware.live/group/${encodeURIComponent(top)}`, target: "_blank", rel: "noopener noreferrer",
          title: `${top}'s profile on ransomware.live`, text: `${top} ↗` })] : []));
  }

  // link(name): the group's profile on ransomware.live (background, techniques, exploited flaws).
  const fill = (id, rows, link) => {
    // The five largest, and any tied with the fifth (no cut between equal counts); the rest is on ransomware.live.
    const cut = rows.length > 5 ? rows[4].count : 0;
    rows = rows.filter((r, i) => i < 5 || r.count === cut);
    const box = $(id), max = Math.max(1, ...rows.map((r) => r.count));
    box.replaceChildren();
    if (!rows.length) { box.append(el("li", {}, el("span", { text: "–" }))); return; }
    for (const r of rows) {
      const bar = el("i");
      bar.style.width = `${(100 * r.count) / max}%`;
      const name = link && r.name !== "unknown"
        ? el("a", { href: link(r.name), target: "_blank", rel: "noopener noreferrer", title: `${r.name} on ransomware.live`, text: r.name })
        : el("span", { text: r.name });
      box.append(el("li", {}, bar, name, el("b", { text: String(r.count) })));
    }
  };
  fill("rw-groups", rw.top_groups_90d || [], (g) => `https://www.ransomware.live/group/${encodeURIComponent(g)}`);
  // The latest claims: date, group, sector, and the source's list for Switzerland, at that group and day: who and by
  // whom, in one place. None here: the site names no victim of a claim, not even in an address (a claim's own page
  // holds the name in its address). A browser that does not know "#:~:text=" opens the list at its top. Before the first collection that keeps
  // them, the sectors as before.
  const claims = (rw.latest_claims || []).slice(0, 5);
  $("rw-right-head").textContent = claims.length ? "latest claims · not confirmed" : "sectors · 90d";
  if (!claims.length) fill("rw-sectors", rw.top_sectors_90d || []);
  else {
    $("rw-sectors").classList.add("claims");
    $("rw-sectors").replaceChildren(...claims.map((c, k) => {
      const isNew = freshClaim(c);
      // New: the map's ping and the time since it was posted ("3 h ago"), instead of its date.
      const li = el("li", { class: isNew ? "new" : "", title: isNew ? "posted in the last 24 hours" : null },
        isNew ? el("span", { class: "ping-inline warn", "aria-hidden": "true" }) : null,
        el("span", { class: "d", text: isNew ? ago(c.at) : shortDate(c.at) }),
        el("span", { class: "g", text: c.group }),
        el("span", { class: "s", text: c.sector || "sector not given" }),
        el("a", { href: `https://www.ransomware.live/map/CH#:~:text=${textPart(c.group)},${textPart(c.at.slice(0, 10))}`, target: "_blank", rel: "noopener noreferrer",
          title: "See who, on ransomware.live", "aria-label": `See who ${c.group} claims, on ransomware.live`, text: "↗" }));
      li.style.setProperty("--i", k);  // rows come in one after another (style.css)
      return li;
    }));
  }
  const attr = safeHref(rw.attribution);
  if (attr) $("rw-attr").href = attr;
}

function feedClusters(period) {
  const q = state.q.trim().toLowerCase();
  return clusters(period.filter((i) =>
    (!state.swiss || i.swiss) &&
    (!state.source || i.source === state.source) &&
    (!q || fold(i.title).includes(fold(q)))))
    .filter((c) => !state.place || clusterInPlace(c, state.place))
    .filter((c) => !state.day || c.items.some((i) => nearDay(i.published, state.day)))
    .sort((a, b) => b.newest.published.localeCompare(a.newest.published));
}

function renderFeed(period) {
  const all = feedClusters(period);
  const counts = {};
  for (const c of all) counts[c.latest.category] = (counts[c.latest.category] || 0) + 1;
  // "All" leaves out the Other stories (context pieces, not news) while nothing is searched or filtered;
  // they stay one click away under their own chip, and a search or filter shows them again.
  const browsing = !state.q.trim() && !state.source && !state.place && !state.day;
  const shown = (c) => !browsing || c.latest.category !== "other";
  counts.all = all.filter(shown).length;

  const chips = $("chips"), left = chips.dataset.cat === state.cat ? chips.scrollLeft : null;
  chips.dataset.cat = state.cat;
  chips.replaceChildren();
  for (const [key, label] of CATS) {
    const b = el("button", { type: "button", class: "chip" + (state.cat === key ? " active" : ""), "aria-pressed": String(state.cat === key) },
      label, el("b", { text: String(counts[key] || 0) }));
    b.addEventListener("click", () => { state.cat = key; state.shown = PAGE; refilter($("chips")); });
    chips.append(b);
  }
  slidePicks();
  // On a phone the tabs slide sideways: the one picked is brought in full view, clear of the arrows; new data leaves them where they are.
  const on = chips.querySelector(".active"), over = on.offsetLeft + on.offsetWidth + 60 - chips.clientWidth;
  if (left !== null) chips.scrollLeft = left;
  else if (over > chips.scrollLeft) chips.scrollLeft = over;
  else if (on.offsetLeft - 60 < chips.scrollLeft) chips.scrollLeft = on.offsetLeft - 60;
  tabEdges();

  const list = all.filter((c) => (state.cat === "all" ? shown(c) : c.latest.category === state.cat));
  $("feed-count").textContent = `(${list.length})`;
  const pf = $("place-filter");
  pf.replaceChildren();
  if (state.place) {
    const clear = el("button", { type: "button", class: "chip active", "aria-label": `Remove the ${state.place} filter` },
      `place: ${state.place}`, el("b", { text: "✕" }));
    clear.addEventListener("click", () => selectPlace(null, false));
    pf.append(clear);
  }
  if (state.day) {
    const clear = el("button", { type: "button", class: "chip active", "aria-label": `Remove the ${shortDate(state.day)} filter` },
      `around ${shortDate(state.day)}`, el("b", { text: "✕" }));
    clear.addEventListener("click", () => selectDay(null));
    pf.append(clear);
  }
  const feed = $("feed");
  feed.replaceChildren();
  // A filter picked by the reader: the whole list eases in, every time (items already seen do not
  // animate on their own, so a second toggle used to change the list without any motion).
  if (FEED_REFILTER) {
    FEED_REFILTER = false;
    feed.classList.remove("refilter");
    void feed.offsetWidth;
    feed.classList.add("refilter");
  } else {
    feed.classList.remove("refilter");  // a live update: only the stories new to the list ease in
  }
  if (!list.length) feed.append(el("li", {}, el("span"), el("p", { class: "empty", text: "nothing matches these filters" })));
  for (const c of list.slice(0, state.shown)) {
    const item = c.latest;
    const others = [...c.sources].filter((s) => s !== outlet(item));
    // Its latest article's time, if another: only when it reads differently ("2 days ago, updated 2 days ago").
    const updated = c.newest !== item && ago(c.newest.published) !== ago(item.published) ? ago(c.newest.published) : "";
    const seen = FEED_SEEN.has(item.link);
    FEED_SEEN.add(item.link);
    const st = feedStatus(c), fresh = st && st.kind === "new";
    const li = el("li", { class: [seen ? "old" : "", fresh ? "fresh" : ""].join(" ").trim() || undefined },
      el("span", { class: `cat ${item.category}`, text: TAG_LABEL[item.category] || item.category }),
      el("div", {},
        el("div", { class: "title" }, statusPill(st), recapPill(item), link(item.link, item.title)),
        el("div", { class: "info" },
          el("span", { class: "lang", text: (item.lang || "").toUpperCase() }),
          // The source and the time of the article shown; the story's latest article, if another, after it.
          el("span", { class: "src", text: outlet(item) }),
          el("span", { text: ago(item.published) }),
          updated ? el("span", { text: `updated ${updated}` }) : null,
          // Three outlets, then how many more, on one line; the opened story lists them all.
          others.length ? el("span", { class: "also", title: others.join(", "), text: `also: ${others.slice(0, 3).join(", ")}${others.length > 3 ? ` +${others.length - 3}` : ""}` }) : null)));
    if (fresh) glow(li, `feed:${c.items[0].cluster}`);
    feed.append(li);
  }
  const more = $("more");
  more.hidden = list.length <= state.shown;
}

// The sources pill at the top opens the list of sources at the bottom, and scrolls to it.
function sourcesLink() {
  const panel = $("sources-panel");
  const open = () => { panel.open = true; panel.scrollIntoView({ behavior: REDUCED ? "auto" : "smooth", block: "start" }); };
  $("p-sources-link").addEventListener("click", (e) => { e.preventDefault(); open(); history.replaceState(null, "", "#sources-panel"); });
}
// A page opened at #sources-panel: called once the panels above have their height, or the scroll stops short.
function sourcesFromHash() {
  if (location.hash !== "#sources-panel") return;
  $("sources-panel").open = true;
  $("sources-panel").scrollIntoView({ block: "start" });
}

// The sources, by language: a lamp (green: working at the last reading), the name, and what it brought.
const SOURCE_GROUPS = [
  [["French", (s) => s.kind === "press" && s.lang === "fr"]],
  [["German", (s) => s.kind === "press" && s.lang === "de"]],
  [["Italian", (s) => s.kind === "press" && s.lang === "it"], ["English", (s) => s.kind === "press" && s.lang === "en"],
    ["Official", (s) => s.kind === "official"], ["Figures", (s) => ["ransomware", "radar", "statistics"].includes(s.kind)]]];
function renderSources() {
  const box = $("sources"), select = $("f-source"), all = META.sources || [];
  const since = Date.now() - 30 * 86400e3, kept = {};
  for (const i of ITEMS) if (Date.parse(i.published) >= since) kept[i.source] = (kept[i.source] || 0) + 1;
  const up = all.filter((s) => s.ok).length;
  $("sources-state").replaceChildren(el("span", { class: `lamp ${up === all.length ? "ok" : "ko"}` }), el("b", { text: `${up}/${all.length}` }), " working at the last reading");
  const row = (s) => {
    const n = kept[s.id] || 0, figures = !["press", "official"].includes(s.kind);
    return el("li", {}, el("span", { class: `lamp ${s.ok ? "ok" : "ko"}`, title: s.ok ? "working" : "not working" }),
      s.url && s.kind !== "ransomware" ? link(s.url, s.name) : el("span", { text: s.name }),
      s.ok ? (figures ? null : el("b", { text: String(n) })) : el("b", { class: "err", text: s.error === "disabled" ? "disabled" : "unreachable" }));
  };
  box.replaceChildren(...SOURCE_GROUPS.map((column) => el("div", {}, ...column.map(([label, test]) =>
    el("section", {}, el("h3", { text: label }), el("ul", {}, ...all.filter(test).map(row)))))));
  for (const s of META.sources || []) {  // the source filter keeps the usual order
    if (!["ransomware", "radar", "statistics"].includes(s.kind) && !select.querySelector(`option[value="${CSS.escape(s.id)}"]`)) {
      select.append(el("option", { value: s.id, text: s.name }));
    }
  }
}

// The latest alert of the OFCS (Federal Office for Cybersecurity) of the last 7 days, in the status bar: the
// official warning of the moment, at a glance. Its link opens the alert on the OFCS site (source and link
// asked by the OFCS). None in the last 7 days: the line is not shown.
const ALERT_DAYS = 7;
function renderAlert() {
  const a = $("p-alert");
  if (!a) return;
  const since = Date.now() - ALERT_DAYS * 86400e3;
  const latest = ITEMS.filter((i) => i.source === "ofcs" && Date.parse(i.published) >= since)
    .sort((x, y) => y.published.localeCompare(x.published))[0];
  const href = latest && safeHref(latest.link);
  a.hidden = !href;
  if (!href) return;
  a.href = href;
  a.title = `${latest.title} (OFCS, ${shortDate(latest.published.slice(0, 10))})`;
  $("p-alert-text").textContent = `${shortDate(latest.published.slice(0, 10))} · ${latest.title}`;
}

// The map says the period picked beside it, in blue; every other block has its own, in grey. 90 days are offered once the collection has 60: before, the same as 30.
function renderPeriods() {
  const start = coverageStart(), long = start !== null && Date.now() - start >= 60 * 86400e3;
  document.querySelectorAll(".periods button").forEach((b) => {
    const days = Number(b.dataset.days);
    b.classList.toggle("active", days === state.days);
    b.setAttribute("aria-pressed", String(days === state.days));
    b.hidden = days === 90 && !long && state.days !== 90;
  });
  slidePicks();
  document.querySelectorAll(".per.on").forEach((e) => { e.textContent = FIND ? "all dates" : state.incDay ? weekdayDate(state.incDay) : `${state.days}d`; });
}

// The period picked commands the log and the map, beside it, and nothing else.
function renderPeriod() {
  const period = inPeriod(ITEMS);
  renderPeriods();
  renderMap(period);
  renderIncidents(period);
}

function render() {
  if (RENDERED) settle();
  renderAlert();
  renderBrief();
  renderPeriod();
  // A chart fills the height the panel beside it leaves: the fuller panel first, then the chart next to it.
  renderReports();
  renderRadar();
  renderDaily();
  renderFeed(ITEMS);
  if (!RENDERED) holdUntilSeen();
  RENDERED = true;
}

// The charts below the fold grow when they come into view, once, instead of at load where nobody sees them
// (style.css, .wait-view). Not with reduced motion, nor without IntersectionObserver.
function holdUntilSeen() {
  if (REDUCED || !("IntersectionObserver" in window)) return;
  const panels = [...document.querySelectorAll(".chart-panel, section[aria-labelledby='h-rw']")].filter((p) => !onScreen(p));
  if (!panels.length) return;
  const seen = new IntersectionObserver((entries) => {
    for (const e of entries) {
      if (!e.isIntersecting) continue;
      e.target.classList.remove("wait-view");
      seen.unobserve(e.target);
    }
  }, { threshold: 0.3 });
  panels.forEach((p) => { p.classList.add("wait-view"); seen.observe(p); });
}
