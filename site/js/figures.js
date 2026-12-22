/* Swiss Cyber Watch: the key figures: four tiles over the period picked. */
"use strict";

// The incident stories of the period, by cluster id (the collector's list): the map shows those only.
function incidentSet() {
  const F = figures();
  return new Set(F && F.incident_stories ? F.incident_stories : []);
}

// Leak-site claims are counted over 30 days at least: they are posted in bursts, often weeks after the attack,
// so a week says little (as on the ransomware panel). 7 and 30 days: 30; 90 days: 90.
const claimDays = () => Math.max(30, state.days);

// Leak-site claims over claimDays(), from the daily counts (the 30-day figure as the collector counts it).
function claimsInPeriod() {
  const rw = STATS.ransomware;
  if (!rw) return null;
  if (claimDays() === 30 && rw.last30 != null) return rw.last30;
  const since = new Date(dataTime() - claimDays() * 86400e3).toISOString().slice(0, 10);
  return Object.entries(rw.daily90 || {}).filter(([d]) => d > since).reduce((n, [, c]) => n + c, 0);
}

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

// The days of the period, oldest first, as "YYYY-MM-DD" (UTC, like the collector): from the day the
// period starts (a rolling window, so that first day is partly in it) to the day of the data.
// `covered`: the collection ran that day; earlier days hold only what the feeds still listed.
function periodDays() {
  const end = dataTime(), since = end - state.days * 86400e3, start = coverageStart();
  const startDay = start === null ? "" : localDay(start);
  return localDays(since, end).map((day) => ({ day, covered: day >= startDay }));
}

function renderBrief() {
  const F = figures() || {}, claims = claimsInPeriod(), partial = partialPeriod();
  // Every tile's bars add up to its figure: the bars are counted from the same data, by day.
  const days = periodDays(), dim = days.map((d) => !d.covered);
  const since = dataTime() - state.days * 86400e3;
  const byDay = (times) => {
    const m = new Map();
    for (const t of times) if (Date.parse(t) >= since) { const d = localDay(t); m.set(d, (m.get(d) || 0) + 1); }
    return days.map((d) => m.get(d.day) || 0);
  };
  const win = `${state.days}d${partial ? "*" : ""}`;
  const tile = (id, cls, label, value, bars, sub, go, source, full) => {
    let t = $(id);
    if (!t) {
      t = el("a", { id, class: `kpi ${cls}`, href: "#" },
        // label: a string, or [optional start, words, optional end]: the optional parts are left out on narrow screens.
        el("div", { class: "k-top" }, Array.isArray(label)
          ? el("span", { class: "k-lbl" }, el("span", { class: "k-wide", text: label[0] }), label[1], el("span", { class: "k-wide k-end", text: label[2] || "" }))
          : el("span", { class: "k-lbl", text: label }), el("span", { class: "k-win" })),
        el("b", { class: "num" }, el("span", { class: "v" })), el("div", { class: "spark" }), el("div", { class: "k-meta" }));
      t.addEventListener("click", (e) => { e.preventDefault(); goTo(go, source); });
    }
    // Ransomware and web attacks keep their own history: their period is complete whatever the collection start.
    t.querySelector(".k-win").textContent = typeof full === "string" ? full : full ? `${state.days}d` : win;
    // In the colour of the period picked when the tile follows it; in grey, its own period (js/panels.js, renderPeriods).
    t.querySelector(".k-win").classList.toggle("on", typeof full !== "string" || full === `${state.days}d`);
    // The figure in its own span: counting up rewrites its text, and took with it the "+N new" beside it
    // (21.12.2026: never seen on the ransomware tile, except with reduced motion, where nothing counts).
    countUp(t.querySelector(".num .v"), value);
    // A period picked by the reader: the bars of a tile whose figures changed ease in, as the charts do
    // (style.css, .switch .spark.moved); a tile the period does not change (ransomware, 7 to 30 days) stays.
    const spark = t.querySelector(".spark"), sig = `${value}|${bars.outerHTML.length}|${bars.querySelectorAll("rect").length}`;
    spark.classList.toggle("moved", spark.dataset.sig !== undefined && spark.dataset.sig !== sig);
    spark.dataset.sig = sig;
    spark.replaceChildren(bars);
    // sub: a string, or [words shown on narrow screens only, words].
    if (Array.isArray(sub)) t.querySelector(".k-meta").replaceChildren(el("span", { class: "k-narrow", text: sub[0] }), sub[1]);
    else t.querySelector(".k-meta").textContent = sub;
    return t;
  };
  // Incidents: the newest one's start, so the tile says how fresh the log is.
  const starts = Object.values(F.incident_started || {}).sort();
  // None in the period: when the last one was, further back. The zero is not in the alert colour (.nil).
  const past = Object.values(((STATS.periods || {})["90"] || {}).incident_started || {}).sort();
  const latest = starts.length ? `latest ${ago(starts[starts.length - 1])}` : past.length ? `latest ${ago(past[past.length - 1])}` : "none in 90 days";
  const tiles = [
    // "Reported": counted from press and official reports, not every incident in Switzerland. On a phone the
    // word moves from the label (it would wrap) to the line below.
    tile("k-inc", "crit", ["reported ", "incidents"], F.incidents || 0, dayBars(byDay(Object.values(F.incident_started || {})), C.crit, null, dim),
      ["reported · ", `new · ${latest}`], "h-incidents"),
  ];
  const rwData = STATS.ransomware || {};
  tiles[0].classList.toggle("nil", !F.incidents);
  // Mandatory reports to the OFCS: the last whole month, whatever the period (published by month only), and the 13
  // months of the panel. In grey: not the press reports of the first tile. The tiles follow the panels, from the best
  // established to the least: the press, the authorities, the claims of criminals, the automated traffic.
  const reports = latestReports();
  if (reports) {
    const months = reportMonths();
    tiles.push(tile("k-ofcs", "dim", ["", "critical infra", "structure"], reports.n,
      dayBars(months.map((m) => m.n), C.dim, months.map((m) => (m.key === reports.key ? "var(--fg-strong)" : C.dim))),
      "attacks reported by law", "h-reports", null, reportMonth(reports.key, "short")));
  }
  if (claims != null) {
    const rw = rwData.daily90 || {};
    // The most active group, where the collector gives it for the period (30 and 90 days): a group, never a victim.
    const n = claimDays(), top = n === 30 ? rwData.top_group_30d : (rwData.top_groups_90d || [])[0];
    // Claims are known for 90 days whatever the collection start: ransomware.live keeps them. Its days are
    // calendar dates (UTC); one bar per day over claimDays(), so the bars add up to the figure.
    const rwKeys = [];
    for (let k = n - 1; k >= 0; k--) rwKeys.push(new Date(dataTime() - k * 86400e3).toISOString().slice(0, 10));
    const rwTile = tile("k-rw", "warn", "ransomware", claims, dayBars(rwKeys.map((d) => rw[d] || 0), C.warn),
      top ? `claims · top: ${top.name} (${top.count})` : "leak-site claims, not confirmed", "h-rw", null, `${n}d`);
    // Claims posted since the previous visit: "+2 new", beside the figure.
    const fresh = newClaims(rwData);
    const num = rwTile.querySelector(".num");
    num.querySelector(".rw-new")?.remove();
    if (fresh) num.append(el("span", { class: "new-pill rw-new", title: "claims posted in the last 24 hours", text: fresh >= 8 ? "8+ new" : `+${fresh} new` }));
    tiles.push(rwTile);
  }
  // Web attacks (Cloudflare Radar): Switzerland's median rank among targeted countries over the period, and
  // its daily share; a day over twice the 90-day median is unusual, in red (same rule as the Radar panel).
  const rd = (RADAR && RADAR.daily) || {}, rdays = Object.keys(rd).sort();
  if (rdays.length) {
    const sorted = rdays.map((d) => rd[d].share).sort((a, b) => a - b), typical = sorted[Math.floor(sorted.length / 2)];
    const last = rdays[rdays.length - 1], keys = [];
    for (let k = state.days - 1; k >= 0; k--) keys.push(new Date(Date.parse(last) - k * 86400e3).toISOString().slice(0, 10));
    const shares = keys.map((k) => (rd[k] ? rd[k].share : 0));
    const odd = shares.map((v) => typical > 0 && v > 2 * typical);
    const ranks = keys.map((k) => rd[k] && rd[k].rank).filter(Boolean).sort((a, b) => a - b);
    const rank = ranks.length ? ranks[Math.floor(ranks.length / 2)] : null;
    const n = odd.filter(Boolean).length;
    // The figure is the typical rank; the bars are the daily share (higher = more targeted), with the usual
    // share dashed, so a reader sees at once whether the period was quiet.
    const t = tile("k-web", "", "web attacks", 0, shareBars(shares, typical, odd),
      `typical rank · ${n ? `${n} unusual ${n > 1 ? "days" : "day"}` : "no unusual day"}`, "h-radar", null, true);
    const num = t.querySelector(".num .v");
    num.dataset.v = ""; num.textContent = rank ? ordinal(rank) : "100+";
    tiles.push(t);
  }
  $("brief").replaceChildren(...tiles);
}

// Scroll to a panel; with a source, open the feed on it first.
function goTo(id, source) {
  if (source) {
    state.source = source; state.cat = "all"; state.shown = PAGE;
    $("f-source").value = state.source;
    renderFeed(inPeriod(ITEMS));
  }
  $(id).closest("section").scrollIntoView({ behavior: REDUCED ? "auto" : "smooth", block: "start" });
}
