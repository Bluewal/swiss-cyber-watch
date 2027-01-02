// The register's pages, written from its data file (site/data/register-<year>.json, collector/register.py):
//   /register                      the latest year
//   /register/2026                 a year, one line per incident
//   /register/2026/ikea-1c9a7a41   one incident, all its articles
//   /register/2026.csv, /sitemap.xml
// Plain HTML, complete without a script: search engines and readers get the text at once. Nothing is stored for
// these pages: they change with the data file, so there is nothing else to keep up to date.
//
// An address is kept for good. The part that counts is the id at its end, the start of the id of ANY article of the
// incident; the name before it is for reading. A name corrected later, or two incidents joined, redirects.

export const ORIGIN = "https://swisscyberwat.ch";
export const FIRST_YEAR = 2026;
const LANG_RANK = { fr: 0, en: 1, de: 2, it: 3 };  // as lead_item() in collector/outputs.py
const LANGUAGE = { fr: "French", en: "English", de: "German", it: "Italian" };

export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const safeUrl = (u) => (/^https?:\/\//.test(u) ? u : "#");
export const fold = (s) => String(s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
export const slug = (s) => fold(s).replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 40).replace(/-+$/, "");
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

// Swiss time. A source that gives a day and no time (midnight UTC exactly) gets no time here either.
const clock = (options) => { const f = new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/Zurich", ...options }); return (t) => f.format(new Date(t)).replace("Sept", "Sep"); };
const DAY = clock({ day: "numeric", month: "short" });
const LONG_DAY = clock({ day: "numeric", month: "long", year: "numeric" });
const MONTH = clock({ month: "long", year: "numeric" });
const HOUR = clock({ hour: "2-digit", minute: "2-digit" });
const ISO_DAY = (t) => new Intl.DateTimeFormat("sv-SE", { timeZone: "Europe/Zurich" }).format(new Date(t));
const hour = (t) => (/T00:00:00Z$/.test(t) ? "" : HOUR(t));

const outlet = (a) => String(a.source_name || "").replace(/\s*\([^)]*\)$/, "");  // "Le Temps (Cyber)": the feed read, not the outlet
export const outlets = (e) => [...new Set(e.articles.map(outlet))];
const headline = (a) => esc(a.title) || "(title not kept, at the outlet's request)";  // promised on the About page
const newest = (e) => e.articles.reduce((t, a) => (a.published > t ? a.published : t), "");

/** The article whose headline stands for the incident: the same choice as on the dashboard. */
export function lead(e) {
  const rank = (a) => [a.category !== "incident" ? 1 : 0, a.recap ? 1 : 0, LANG_RANK[a.lang] ?? 3, -Date.parse(a.published)];
  return [...e.articles].sort((a, b) => { const x = rank(a), y = rank(b), i = x.findIndex((v, k) => v !== y[k]); return i < 0 ? 0 : x[i] - y[i]; })[0];
}

/** The type of the attack, in the words of the OFCS's statistics, and the way in: only what the press says ("" else). */
const TYPES = { ransomware: "ransomware", ddos: "DDoS", malware: "malware", credentials: "credential theft", leak: "data leak", hacking: "hacking", other: "other type" };
const typeOf = (e) => (Object.hasOwn(TYPES, e.attack) ? TYPES[e.attack] : "");
const routeOf = (e) => ({ supplier: "via a supplier", direct: "its own systems" })[e.route] || "";

/** The incidents shown: those with an organisation named by the press. */
export const listed = (data) => ((data && data.incidents) || []).filter((e) => e.org && e.articles && e.articles.length);
export const address = (e) => `/register/${e.start.slice(0, 4)}/${slug(e.org) || "incident"}-${e.id.slice(0, 8)}`;
export const find = (entries, id8) => entries.find((e) => e.id.startsWith(id8)) || entries.find((e) => e.articles.some((a) => a.id.startsWith(id8)));

/** Offered to search engines: an organisation a headline names, reported by two outlets or three days ago. A page that
 *  says "this organisation was hit" stays for months in a search engine: an article misread by the AI model must be
 *  corrected before, not after. The page itself is on the site at once. */
const WAIT_MS = 3 * 86400e3;
export const settled = (e, now = Date.now()) => e.in_title !== false && (outlets(e).length > 1 || now - Date.parse(e.start) > WAIT_MS);

const NAV = [["/", "dashboard"], ["/register", "register"], ["/about", "about"]];

// The deploy adds a content hash to the three files linked here (collect.yml): keep each address as "/name".
function page({ title, description, path, body, index = true }) {
  return `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<script src="/js/lang.js"></script>
<title>${esc(title)}</title>
${index ? `<link rel="canonical" href="${ORIGIN}${path}">` : '<meta name="robots" content="noindex">'}
<meta name="description" content="${esc(description)}">
<meta name="referrer" content="no-referrer">
<meta name="color-scheme" content="dark">
<meta property="og:site_name" content="Swiss Cyber Watch">
<meta property="og:type" content="article">
<meta property="og:title" content="${esc(title)}">
<meta property="og:description" content="${esc(description)}">
<meta property="og:url" content="${ORIGIN}${path}">
<meta property="og:image" content="${ORIGIN}/og.png">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="manifest" href="/manifest.webmanifest">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<meta name="theme-color" content="#0A0E17">
<link rel="stylesheet" href="/style.css">
<link rel="stylesheet" href="/register.css">
<script src="/register.js" defer></script>
</head>
<body>
<header class="top">
  <div class="wrap topbar">
    <a class="brand" href="/"><img src="/logo.svg" width="410" height="51" alt=""><span class="brand-text" translate="no">swiss-cyber-watch</span></a>
    <div class="topnav"><nav class="periods" aria-label="Pages">${NAV.map(([href, name]) => `<a class="navlink${name === "register" ? " active" : ""}" href="${href}">${name}</a>`).join("")}</nav><a class="navlink" id="lang" href="?lang=fr" lang="fr" hreflang="fr" title="Lire le site en français">fr</a></div>
  </div>
</header>
<main class="wrap reg">
${body}
</main>
<footer>
  <div class="wrap foot">
    <span><span class="st">●</span> built by <a target="_blank" href="https://lucienpannatier.ch" rel="noopener">Lucien Pannatier</a></span>
    <span><a href="/">dashboard</a> · <a href="/about">about</a> · <a href="/about#corrections">report an error</a> · <a href="/feed-incidents.xml">rss</a> · <a target="_blank" href="https://github.com/Bluewal/swiss-cyber-watch" rel="noopener noreferrer">source code</a> · titles belong to their publishers</span>
  </div>
</footer>
</body>
</html>
`;
}

function dayStrip(entries, month) {
  const [y, m] = month.split("-").map(Number), last = new Date(Date.UTC(y, m, 0)).getUTCDate();
  const byDay = new Map();
  for (const e of entries) byDay.set(ISO_DAY(e.start), (byDay.get(ISO_DAY(e.start)) || 0) + 1);
  const cells = Array.from({ length: last }, (_, i) => {
    const day = `${month}-${String(i + 1).padStart(2, "0")}`, n = byDay.get(day) || 0;
    const tick = i === 0 || (i + 1) % 5 === 0 ? i + 1 : "·";
    const label = `${DAY(`${day}T12:00:00Z`)}: ${plural(n, "incident")}`;
    return n ? `<button type="button" data-day="${day}" aria-pressed="false" aria-label="${label}, show only them" title="${label}">${"<i></i>".repeat(n)}<span>${tick}</span></button>` : `<span class="none"><span>${tick}</span></span>`;
  });
  return `<div class="reg-days" role="group" aria-label="Incidents per day">${cells.join("")}</div>`;
}

function row(e) {
  const a = lead(e), day = ISO_DAY(e.start);
  return `<tr role="row" data-s="${esc(fold([e.org, e.place, e.canton, a.title].join(" ")))}" data-c="${esc(e.canton)}" data-k="${typeOf(e) ? e.attack : "unknown"}" data-d="${day}">
<td role="cell" class="d"><time datetime="${day}">${DAY(e.start)}</time></td>
<th role="rowheader" scope="row"><a href="${address(e)}"><span>${esc(e.org)}</span></a></th>
<td role="cell" class="p">${esc(e.place || (e.canton ? "canton" : "not named"))} <span>${esc(e.canton)}</span>${e.head_office ? "<small>head office</small>" : ""}</td>
<td role="cell" class="t"><a target="_blank" href="${esc(safeUrl(a.link))}" rel="noopener noreferrer" lang="${esc(a.lang)}">${headline(a)}</a><small>${esc(outlet(a))}${typeOf(e) ? ` · <b>${typeOf(e)}</b>` : ""}${e.route === "supplier" ? ` · <b>${routeOf(e)}</b>` : ""}</small></td>
<td role="cell" class="n">${outlets(e).length}<span> source${outlets(e).length === 1 ? "" : "s"}</span></td>
</tr>`;
}

const byMonth = (entries) => {
  const months = new Map();
  for (const e of entries) { const m = ISO_DAY(e.start).slice(0, 7); months.set(m, [...(months.get(m) || []), e]); }
  return [...months];
};
const cantonsOf = (entries) => {
  const cantons = new Map();
  for (const e of entries) if (e.canton) cantons.set(e.canton, (cantons.get(e.canton) || 0) + 1);
  return [...cantons].sort();
};
const typesOf = (entries) => {
  const types = new Map(Object.keys(TYPES).map((k) => [k, 0]));  // every category, at zero too
  for (const e of entries) { const k = typeOf(e) ? e.attack : "unknown"; types.set(k, (types.get(k) || 0) + 1); }
  return [...types].sort((a, b) => (a[0] === "unknown") - (b[0] === "unknown") || b[1] - a[1]).map(([k, n]) => [k, TYPES[k] || "type not said", n]);
};

/** The figures of a year or of one of its months: how many, where, and the types of attack. */
function figures(period, entries, hidden) {
  const articles = entries.reduce((n, e) => n + e.articles.length, 0), cantons = cantonsOf(entries).length, types = typesOf(entries);
  const latest = entries.reduce((t, e) => (newest(e) > t ? newest(e) : t), ""), max = Math.max(1, ...types.map(([, , n]) => n));
  const suppliers = entries.filter((e) => e.route === "supplier").length;
  return `<div class="reg-fig" data-p="${period}"${hidden ? " hidden" : ""}>
<p class="reg-sum"><b class="hot">${entries.length}</b> incident${entries.length === 1 ? "" : "s"} · <b>${articles}</b> articles · <b>${cantons}</b> canton${cantons === 1 ? "" : "s"}${latest ? ` · last article ${LONG_DAY(latest)}` : ""}</p>
<ol class="reg-types">${types.map(([k, name, n]) => `<li${k === "unknown" ? ' class="none"' : ""}><span>${name}</span><svg viewBox="0 0 100 1" preserveAspectRatio="none" aria-hidden="true"><rect width="${(100 * n / max).toFixed(1)}" height="1"/></svg><b>${n}</b></li>`).join("")}</ol>${suppliers ? `
<p class="reg-sum reg-via"><b>${suppliers}</b> <span>via a supplier</span></p>` : ""}
</div>`;
}

/** entries: the incidents of the year, newest first. byYear: every year that has some, as readAll gives them. */
export function yearPage(year, entries, byYear) {
  const months = byMonth(entries), others = byYear.map(([y]) => y).filter((y) => y !== year);
  const body = `<h1>Cyberattacks in Switzerland, ${year}</h1>
<p class="reg-lede">The incidents reported by the Swiss press: who was hit, where, when, and by which outlets. One organisation hit is one incident. Nothing here expires.</p>
<p class="reg-note">Press reports, not verified by this site.${year === FIRST_YEAR ? " Collection started on 14 December 2026: what came before is incomplete." : ""}</p>
${figures(year, entries)}
${months.map(([m, list]) => figures(m, list, true)).join("\n")}
${others.length ? `<p class="reg-years">other years: ${others.map((y) => `<a href="/register/${y}">${y}</a>`).join(" · ")}</p>` : ""}
<form class="reg-find" hidden>
<label>Organisation, place or headline<input type="search" id="reg-q" placeholder="grep register…" autocomplete="off"></label>
<label>Period<select id="reg-p">${byYear.map(([y, list]) => `<optgroup label="${y}"><option value="${y}"${y === year ? " selected" : ""}>all of ${y} (${list.length})</option>${byMonth(list).map(([m, l]) => `<option value="${m}">${MONTH(`${m}-15T12:00:00Z`)} (${l.length})</option>`).join("")}</optgroup>`).join("")}</select></label>
<label>Canton<select id="reg-c"><option value="">all cantons</option>${cantonsOf(entries).map(([c, n]) => `<option value="${esc(c)}" data-name="${esc(c)}">${esc(c)} (${n})</option>`).join("")}</select></label>
<label>Type of attack<select id="reg-k"><option value="">all types</option>${typesOf(entries).filter(([, , n]) => n).map(([k, name, n]) => `<option value="${k}" data-name="${name}">${name} (${n})</option>`).join("")}</select></label>
<p role="status" id="reg-status"></p>
</form>
<p id="reg-none" hidden># No incident matches. The press may not have reported it, or this site missed it.</p>
${months.map(([m, list], i) => `<details class="reg-month"${i === 0 ? " open" : ""}>
<summary><h2>${MONTH(`${m}-15T12:00:00Z`)}</h2><span>${plural(list.length, "incident")}</span></summary>
${list.length > 1 ? dayStrip(list, m) : ""}
<div class="reg-box"><table role="table">
<thead role="rowgroup"><tr role="row"><th role="columnheader" scope="col">reported</th><th role="columnheader" scope="col">organisation</th><th role="columnheader" scope="col">place</th><th role="columnheader" scope="col">headline</th><th role="columnheader" scope="col">sources</th></tr></thead>
<tbody role="rowgroup">
${list.map(row).join("\n")}
</tbody></table></div>
</details>`).join("\n")}
<section class="reg-how">
<h2>How to read it</h2>
<p>The date is that of the first article, not of the attack. Under "head office", the place is where the organisation is based: the attack is not known to have happened there.</p>
<p>The type of attack is the one an article states, in the words of the federal statistics. Most first reports only say "cyberattack": the type is then not said, rather than guessed. Stolen data followed by a ransom demand is a data leak; ransomware means that systems were encrypted.</p>
<p>Ransomware claims made by criminals are not listed: an incident enters when the press reports it. One whose organisation is not named is left out. The method is on the <a href="/about">about page</a>.</p>
<p>Errors are corrected, and every correction is public. A fact reported by the press is not removed. Something wrong or missing? <a href="/about#corrections">Report it</a>.</p>
<p>To reuse it, naming the source: <a href="/register/${year}.csv">CSV</a> (opens in Excel), <a href="/data/register-${year}.json">JSON</a>, <a href="/feed-incidents.xml">RSS</a>.</p>
</section>`;
  return page({
    title: `Cyberattacks in Switzerland, ${year}: the register · Swiss Cyber Watch`,
    description: `${plural(entries.length, "cyber incident")} reported by the Swiss press in ${year}: organisation, place, date and every article. ${entries.slice(0, 6).map((e) => e.org).join(", ")}…`,
    path: `/register/${year}`, body,
  });
}

/** all: the incidents of every year read, newest first. */
export function incidentPage(e, all, now) {
  const at = all.indexOf(e), older = all[at + 1], newer = all[at - 1];
  const first = e.articles[0], out = outlets(e), langs = new Set(e.articles.map((a) => a.lang)).size;
  const place = [e.place, e.canton].filter(Boolean).join(" ") || "not named";
  const again = all.filter((x) => x !== e && fold(x.org) === fold(e.org));
  const when = LONG_DAY(e.start), year = e.start.slice(0, 4);
  const near = (x, text) => (x ? `<a href="${address(x)}">${text(`${esc(x.org)}, ${DAY(x.start)}`)}</a>` : "<span></span>");
  const body = `<div class="reg-one">
<a class="reg-back" href="/register/${year}">← register ${year}</a>
<h1 class="reg-org">${esc(e.org)}</h1>
<p class="reg-lede">Cyber incident reported by the Swiss press on ${when}.</p>
<dl class="reg-facts">
<div><dt>first reported</dt><dd>${[DAY(first.published), hour(first.published)].filter(Boolean).join(", ")} by ${esc(outlet(first))}</dd></div>
<div><dt>place</dt><dd>${esc(place)}${e.head_office ? " <span>(head office)</span>" : ""}</dd></div>
<div><dt>type of attack</dt><dd>${typeOf(e) || "not said"}</dd></div>
${routeOf(e) ? `<div><dt>way in</dt><dd>${routeOf(e)}</dd></div>
` : ""}<div><dt>reported by</dt><dd>${plural(out.length, "outlet")}${langs > 1 ? `, ${langs} languages` : ""}</dd></div>
</dl>
${again.length ? `<p class="reg-again">Also in the register: ${again.map((x) => `<a href="${address(x)}">${LONG_DAY(x.start)}</a>`).join(", ")}</p>` : ""}
<h2>${e.articles.length === 1 ? "Article" : "Articles"}</h2>
<ol class="reg-line">
${e.articles.map((a) => `<li><time datetime="${esc(a.published)}">${DAY(a.published)} ${hour(a.published)}</time><div><a target="_blank" href="${esc(safeUrl(a.link))}" rel="noopener noreferrer" lang="${esc(a.lang)}">${headline(a)}</a><small>${esc(outlet(a))} · ${LANGUAGE[a.lang] || esc(a.lang)}${a.recap ? " · covers several incidents" : ""}</small></div></li>`).join("\n")}
</ol>
<p class="reg-note">As reported by the press, not verified by this site. The titles are the original ones and belong to their publishers. An error? <a href="/about#corrections">Report it</a>: corrections are public.</p>
<nav class="reg-near" aria-label="Other incidents">${near(older, (t) => `← ${t}`)}${near(newer, (t) => `${t} →`)}</nav>
</div>`;
  return page({
    title: `${e.org}: cyber incident reported on ${when} · Swiss Cyber Watch`,
    description: `${e.org}${place === "not named" ? "" : ` (${place})`}: cyber incident reported by ${out.slice(0, 4).join(", ")}${out.length > 4 ? ` and ${out.length - 4} more` : ""}. “${lead(e).title}”`,
    path: address(e), body, index: settled(e, now),
  });
}

export const missingPage = () => page({
  title: "Not in the register · Swiss Cyber Watch", description: "No incident at this address.", path: "/register", index: false,
  body: '<h1>Not in the register</h1><p class="reg-lede">There is no incident at this address. It may have been corrected: an article read as an incident by mistake is taken out.</p><p><a href="/register">See the register</a></p>',
});

// ";" and the mark at the start: Excel, set for Switzerland, opens it in columns with its accents.
export function csv(entries) {
  const cell = (v) => { let s = String(v ?? ""); if (/^[=+\-@\t\r]/.test(s)) s = `'${s}`; return /[";\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };
  const rows = entries.map((e) => { const a = lead(e); return [ISO_DAY(e.start), e.org, e.place, e.canton, e.head_office ? "head office" : "", a.title, a.link, e.articles.length, outlets(e).join(", "), ORIGIN + address(e), typeOf(e), e.route || ""]; });
  return "\ufeff" + [["first_reported", "organisation", "place", "canton", "place_is", "headline", "headline_link", "articles", "outlets", "page", "attack_type", "way_in"], ...rows].map((r) => r.map(cell).join(";")).join("\r\n") + "\r\n";
}

export function sitemap(byYear, now) {
  const url = (path, mod) => `  <url><loc>${ORIGIN}${path}</loc>${mod ? `<lastmod>${mod.slice(0, 10)}</lastmod>` : ""}</url>`;
  const last = (list) => list.reduce((t, e) => (newest(e) > t ? newest(e) : t), "");
  const lines = [url("/"), url("/about"), url("/a-propos"), url("/changelog")];
  for (const [year, list] of byYear) lines.push(url(`/register/${year}`, last(list)), ...list.filter((e) => settled(e, now)).map((e) => url(address(e), newest(e))));
  return `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${lines.join("\n")}\n</urlset>\n`;
}

/* ---- reading and answering ---- */

// The pages' own headers (_headers does not apply to a Function): the same as site/_headers, checked by a test.
export const SECURITY = {
  "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'; require-trusted-types-for 'script'; trusted-types 'none'; upgrade-insecure-requests",
  "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "DENY",
  "Referrer-Policy": "no-referrer",
  "Permissions-Policy": "accelerometer=(), camera=(), geolocation=(), gyroscope=(), magnetometer=(), microphone=(), payment=(), usb=()",
  "Cross-Origin-Opener-Policy": "same-origin",
};

export function answer(body, type = "text/html; charset=utf-8", status = 200, extra = {}) {
  return new Response(body, { status, headers: { ...SECURITY, "Content-Type": type, "Cache-Control": "public, max-age=60", ...extra } });
}
export const redirect = (path, status = 301) => new Response(null, { status, headers: { ...SECURITY, Location: path, "Cache-Control": "public, max-age=300" } });

/** A year of the register: from KV (live), else the copy of the last deploy. null: no such year. */
async function readYear(year, env, origin) {
  const key = `data/register-${year}.json`;
  try { const text = env.DATA && await env.DATA.get(key, { type: "text", cacheTtl: 60 }); if (text) return listed(JSON.parse(text)); } catch (e) { /* the copy below */ }
  try { const res = env.ASSETS && await env.ASSETS.fetch(new URL(`/${key}`, origin)); if (res && res.ok) return listed(await res.json()); } catch (e) { /* none */ }
  return null;
}

/** Every year with incidents, the latest first: [[2027, […]], [2026, […]]]. */
export async function readAll(env, origin, now = new Date()) {
  const years = [];
  for (let y = now.getUTCFullYear(); y >= FIRST_YEAR; y--) years.push(y);
  const lists = await Promise.all(years.map((y) => readYear(y, env, origin)));
  return years.map((y, i) => [y, lists[i] || []]).filter(([, list]) => list.length);
}
