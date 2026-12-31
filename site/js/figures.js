/* Swiss Cyber Watch: the key figures: four tiles, a summary that does not move. */
"use strict";

// The incident stories of the period, by cluster id (the collector's list): the map shows those only.
function incidentSet() {
  const F = figures();
  return new Set(F && F.incident_stories ? F.incident_stories : []);
}

// Each tile keeps its own period, whatever the one picked for the log and the map. Leak-site claims are counted over
// 30 days: they are posted in bursts, often weeks after the attack, so a week says little. Web attacks: 30 too, for a recent state at the
// top; their panel shows 90 days, all the history kept, over which the usual level is measured.
const TILE_DAYS = 7, CLAIM_DAYS = 30, RADAR_DAYS = 30;

// Leak-site claims over CLAIM_DAYS, as the collector counts them.
const claimsInPeriod = () => (STATS.ransomware ? STATS.ransomware.last30 : null);

// The key figures as four tiles, each with its days drawn as small bars. Each tile leads to its panel.
// Days before the collection started are drawn as dots, not as zero: no trend is shown that the data cannot give.
function dayBars(values, color, colors, dim) {
  const W = 200, H = 30, n = values.length, gap = n > 40 ? 0.6 : 1.5, bw = W / n - gap;
  const max = Math.max(1, ...values.map((v) => v || 0));
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: "none", "aria-hidden": "true",
    "data-sum": values.reduce((a, v) => a + (v || 0), 0) });  // checked by the tests: the bars add up to the figure
  values.forEach((v, k) => {
    const x = k * (W / n);
    if (dim && dim[k] && !v) root.append(svg("rect", { x, y: H - 1, width: bw, height: 1, class: "nodata" }));
    else {
      const r = svg("rect", { x, y: H - Math.max(1.5, (v / max) * H), width: bw, height: Math.max(1.5, (v / max) * H),
        fill: (colors && colors[k]) || color, class: `${v ? "on" : "zero"}${dim && dim[k] ? " early" : ""}` });
      r.style.setProperty("--i", k);  // the bars rise one after another (style.css, .spark rect)
      root.append(r);
    }
  });
  return root;
}

// Switzerland's daily share of web attacks: bars from zero (a small move stays small), the usual level
// (the 90-day median) as a dashed line, unusual days (over twice that median) in red, as on the Radar chart.
function shareBars(values, typical, odd) {
  const W = 200, H = 30, n = values.length, gap = n > 40 ? 0.6 : 1.5, bw = W / n - gap;
  const max = Math.max(1e-9, ...values, typical * 1.25);
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: "none", "aria-hidden": "true" });
  values.forEach((v, k) => {
    const h = v ? Math.max(1.5, (v / max) * H) : 1;
    const r = svg("rect", { x: k * (W / n), y: H - h, width: bw, height: h,
      fill: odd[k] ? C.crit : C.blue, class: v ? "on" : "zero" });
    r.style.setProperty("--i", k);
    root.append(r);
  });
  if (typical > 0) {
    const y = (H - (typical / max) * H).toFixed(1);
    root.append(svg("line", { x1: 0, x2: W, y1: y, y2: y, stroke: C.line, "stroke-width": 1,
      "stroke-dasharray": "3 3", "vector-effect": "non-scaling-stroke", opacity: 0.7, class: "typical" }));
  }
  return root;
}

// The days of the period, oldest first, as "YYYY-MM-DD" (the reader's days): from the day the
// period starts to the day of the data.
// `covered`: the collection ran that day; earlier days hold only what the feeds still listed.
function periodDays(n) {
  const end = dataTime(), since = periodStart(n), start = coverageStart();
  const startDay = start === null ? "" : localDay(start);
  return localDays(since, end).map((day) => ({ day, covered: day >= startDay }));
}

function renderBrief() {
  const F = figures(TILE_DAYS) || {}, claims = claimsInPeriod(), partial = partialPeriod(TILE_DAYS);
  // Every tile's bars add up to its figure: the bars are counted from the same data, by day.
  const days = periodDays(TILE_DAYS), since = periodStart(TILE_DAYS);
  // Abroad, whole Swiss days touch one more of the reader's: that first one is left out when it is empty, as above the log.
  if (days.length > TILE_DAYS && !Object.values(F.incident_started || {}).some((t) => Date.parse(t) >= since && localDay(t) === days[0].day)) days.shift();
  const dim = days.map((d) => !d.covered);
  const byDay = (times) => {
    const m = new Map();
    for (const t of times) if (Date.parse(t) >= since) { const d = localDay(t); m.set(d, (m.get(d) || 0) + 1); }
    return days.map((d) => m.get(d.day) || 0);
  };
  const win = `${TILE_DAYS}d${partial ? "*" : ""}`;
  const tile = (id, cls, label, value, bars, sub, go, source, full) => {
    let t = $(id);
    if (!t) {
      t = el("a", { id, class: `kpi ${cls}`, href: `#${go}` },
        // label: a string, or [optional start, words, optional end]: the optional parts are left out on narrow screens.
        el("div", { class: "k-top" }, Array.isArray(label)
          ? el("span", { class: "k-lbl" }, el("span", { class: "k-wide", text: label[0] }), label[1], el("span", { class: "k-wide k-end", text: label[2] || "" }))
          : el("span", { class: "k-lbl", text: label }), el("span", { class: "k-win" })),
        el("b", { class: "num" }, el("span", { class: "v" })), el("div", { class: "spark" }), el("div", { class: "k-meta" }));
      t.addEventListener("click", (e) => { if (e.metaKey || e.ctrlKey || e.shiftKey) return; e.preventDefault(); goTo(go, source); });
    }
    // Each tile has its own period, always the same: the summary does not move with the period of the log.
    // full: a period of its own, or [number, its unit, the unit on narrow screens].
    const kwin = t.querySelector(".k-win");
    if (Array.isArray(full)) kwin.replaceChildren(full[0], el("span", { class: "k-wide", text: full[1] }), el("span", { class: "k-narrow", text: full[2] }));
    else kwin.textContent = full || win;
    // The figure in its own span: counting up rewrites its text, and took with it the "+N new" beside it
    // (21.12.2026: never seen on the ransomware tile, except with reduced motion, where nothing counts).
    countUp(t.querySelector(".num .v"), value);
    const spark = t.querySelector(".spark");
    spark.replaceChildren(bars);
    // sub: a string, or [words left out on narrow screens, words].
    if (Array.isArray(sub)) t.querySelector(".k-meta").replaceChildren(el("span", { class: "k-wide", text: sub[0] }), sub[1]);
    else t.querySelector(".k-meta").textContent = sub;
    return t;
  };
  // Incidents: the newest one's start, so the tile says how fresh the log is.
  const starts = Object.values(F.incident_started || {}).sort();
  // None in the period: when the last one was, further back. The zero is not in the alert colour (.nil).
  const past = Object.values(((STATS.periods || {})["90"] || {}).incident_started || {}).sort();
  const latest = starts.length ? `latest ${ago(starts[starts.length - 1])}` : past.length ? `latest ${ago(past[past.length - 1])}` : "none in 90 days";
  // Without the collector's figures (file not loaded) there is no tile: a zero would be false.
  const tiles = !figures(TILE_DAYS) ? [] : [
    // "Reported": counted from press and official reports, not every incident in Switzerland. On a phone
    // the word would wrap: the title of the log, right below, says it.
    tile("k-inc", "crit", ["reported ", "incidents"], F.incidents || 0, dayBars(byDay(Object.values(F.incident_started || {})), C.crit, null, dim),
      ["new · ", latest], "h-incidents"),
  ];
  const rwData = STATS.ransomware || {};
  // A figure is lit when it has just moved (style.css, .lit): an incident of the last 24 hours, a month of reports or
  // the last day of web attacks over twice the usual level. Never the claims of criminals.
  if (tiles.length) {
    tiles[0].classList.toggle("nil", !F.incidents);
    tiles[0].classList.toggle("lit", starts.length > 0 && Date.now() - Date.parse(starts[starts.length - 1]) < 86400e3);
  }
  // Mandatory reports to the OFCS: the last whole month, whatever the period (published by month only), and a year
  // of months (31.12.2026: "Nov" in the corner made its bars look like days of November). In grey: not the press reports of the first tile. The tiles follow the panels, from the best
  // established to the least: the press, the authorities, the claims of criminals, the automated traffic.
  const reports = latestReports();
  if (reports) {
    const months = reportMonths(), year = months.slice(-12);
    tiles.push(tile("k-ofcs", "dim", ["", "critical infra", "structure"], reports.n,
      dayBars(year.map((m) => m.n), C.dim, year.map((m) => (m.key === reports.key ? "var(--fg-strong)" : C.dim))),
      ["attacks ", `in ${reportMonth(reports.key, "short")} · usually ${usualMonth(months)}`], "h-reports", null,
      [`${year.length}`, " months", "m"]));
    tiles[tiles.length - 1].classList.toggle("lit", reports.n > 2 * usualMonth(months));
  }
  if (claims != null) {
    const rw = rwData.daily90 || {};
    const n = CLAIM_DAYS, last = (rwData.latest_claims || [])[0];
    // Claims are known for 90 days whatever the collection start: ransomware.live keeps them. Its days are
    // calendar dates (UTC); one bar per day over CLAIM_DAYS, so the bars add up to the figure.
    const rwKeys = [];
    for (let k = n - 1; k >= 0; k--) rwKeys.push(new Date(dataTime() - k * 86400e3).toISOString().slice(0, 10));
    tiles.push(tile("k-rw", "warn", "ransomware", claims, dayBars(rwKeys.map((d) => rw[d] || 0), C.warn),
      last ? `claims · latest ${ago(last.at)}` : "leak-site claims, not confirmed", "h-rw", null, `${n}d`));
  }
  // Web attacks (Cloudflare Radar): Switzerland's median rank among targeted countries over the period, and
  // its daily share; a day over twice the 90-day median is unusual, in red (same rule as the Radar panel).
  const rd = (RADAR && RADAR.daily) || {}, rdays = Object.keys(rd).sort();
  if (rdays.length) {
    const sorted = rdays.map((d) => rd[d].share).sort((a, b) => a - b), typical = sorted[Math.floor(sorted.length / 2)];
    const last = rdays[rdays.length - 1], keys = [];
    for (let k = RADAR_DAYS - 1; k >= 0; k--) keys.push(new Date(Date.parse(last) - k * 86400e3).toISOString().slice(0, 10));
    const shares = keys.map((k) => (rd[k] ? rd[k].share : 0));
    const odd = shares.map((v) => typical > 0 && v > 2 * typical);
    const ranks = keys.map((k) => rd[k] && rd[k].rank).filter(Boolean).sort((a, b) => a - b);
    const rank = ranks.length ? ranks[Math.floor(ranks.length / 2)] : null;
    const n = odd.filter(Boolean).length;
    // The figure is the median rank; the bars are the daily share (higher = more targeted), with the usual
    // share dashed, so a reader sees at once whether the period was quiet.
    const t = tile("k-web", "", "web attacks", 0, shareBars(shares, typical, odd),
      !rank ? "not in the top 100 targets" : n ? `most targeted · ${n} unusual ${n > 1 ? "days" : "day"}` : "most targeted country", "h-radar", null, `${RADAR_DAYS}d`);
    const num = t.querySelector(".num .v");
    num.dataset.v = ""; num.textContent = rank ? ordinal(rank) : "100+";
    t.classList.toggle("lit", odd[odd.length - 1]);
    tiles.push(t);
  }
  $("brief").replaceChildren(...tiles);
}

// Scroll to a panel; with a source, open the feed on it first.
function goTo(id, source) {
  if (source) {
    state.source = source; state.cat = "all"; state.shown = PAGE;
    $("f-source").value = state.source;
    renderFeed(ITEMS);
  }
  $(id).closest("section").scrollIntoView({ behavior: REDUCED ? "auto" : "smooth", block: "start" });
}
