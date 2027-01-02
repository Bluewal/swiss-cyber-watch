/* site/fr.html, the dashboard's own page in French (swisscyberwat.ch/fr): site/index.html with the texts of
   site/lang/fr.js written in it, so that a search engine finds a page in French. Never edited by hand: after a change
   to index.html or fr.js, run it again (tests/test_lang.py says when it was forgotten).

    node tools/french_page.mjs            writes site/fr.html
    node tools/french_page.mjs --print    prints it */
import { readFileSync, writeFileSync } from "node:fs";

const site = new URL("../site/", import.meta.url), read = (name) => readFileSync(new URL(name, site), "utf8");

// The dictionary, as the browser runs it, with no page to translate.
globalThis.window = {};
globalThis.document = { documentElement: { nodeType: 0 } };
globalThis.MutationObserver = class { observe() {} };
(0, eval)(`(() => {${read("lang/fr.js")}})()`);
const say = window.SAY;

// The head: what a search engine and a link preview show. Each must be found once in index.html.
const HEAD = [
  ['<html lang="en">', '<html lang="fr" data-live>'],
  [/<meta name="description" content="[^"]*">/, '<meta name="description" content="Les cyberattaques et fuites de données en Suisse rapportées par la presse : quelle organisation a été touchée, où et quand. Mis à jour toutes les 30 minutes, à partir de médias en français, allemand, italien et anglais.">'],
  [/<meta property="og:description" content="[^"]*">/, '<meta property="og:description" content="Les cyberincidents suisses, d\'après la presse : qui a été touché, où et quand. Titres d\'origine, avec un lien vers la source.">'],
  ['<meta property="og:url" content="https://swisscyberwat.ch/">', '<meta property="og:url" content="https://swisscyberwat.ch/fr">\n<meta property="og:locale" content="fr_CH">'],
  [/<meta property="og:image:alt" content="[^"]*">/, '<meta property="og:image:alt" content="Swiss Cyber Watch : les cyberincidents suisses, d\'après la presse.">'],
  ['<link rel="canonical" href="https://swisscyberwat.ch/">', '<link rel="canonical" href="https://swisscyberwat.ch/fr">'],
  // The site's name for search engines is read on the home page only.
  [/<!-- The name search engines show[^\n]*\n<script type="application\/ld\+json">[^\n]*\n/, ""],
  ["<body>", "<body>\n<!-- Written by tools/french_page.mjs from index.html and lang/fr.js: change those, not this file. -->"],
  ['id="lang" href="/fr" lang="fr" hreflang="fr"', 'id="lang" href="/?lang=en" lang="en" hreflang="en"'],
  ["This dashboard needs JavaScript to render the data.", "Ce tableau de bord a besoin de JavaScript pour afficher les données."],
];
const LINKS = { "./": "/fr", "about.html": "/a-propos", "about.html#corrections": "/a-propos#corrections",
  "https://www.bacs.admin.ch/en/statistics-reporting-obligation": "https://www.bacs.admin.ch/fr/statistiques-obligation-de-signaler",
  "https://www.bacs.admin.ch/en/reporting-obligation": "https://www.bacs.admin.ch/fr/obligation-de-signaler" };

let html = read("index.html");
for (const [from, to] of HEAD) {
  if (html.split(from).length !== 2) throw new Error(`index.html changed, not found once: ${from}`);
  html = html.replace(from, () => to);
}

const VOID = /^(meta|link|img|input|br|path|circle)$/;
const open = [];  // the elements around the text read: [name, left as written]
const out = html.split(/(<!--[\s\S]*?-->|<[^>]+>)/).map((part) => {
  const kept = open.length > 0 && open.at(-1)[1];
  if (/^<[!]/.test(part)) return part;
  if (part.startsWith("</")) { open.pop(); return part; }
  if (!part.startsWith("<")) return kept ? part : say(part);
  const name = /^<(\w+)/.exec(part)[1];
  // As KEEP in fr.js: names stay; the command line's own texts are translated, not its command (fr.js knows none of it).
  const keep = kept || /^(script|style)$/.test(name) || (/translate="no"/.test(part) && !/id="cmdline"/.test(part));
  if (!VOID.test(name) && !part.endsWith("/>")) open.push([name, keep]);
  if (keep) return part;
  return part.replace(/ (title|aria-label|placeholder)="([^"]*)"/g, (all, attr, text) => (name === "link" || / id="lang"/.test(part) ? all : ` ${attr}="${say(text)}"`))
    .replace(/ href="([^"]*)"/, (all, to) => (name === "a" && Object.hasOwn(LINKS, to) ? ` href="${LINKS[to]}"` : all));
}).join("")
  .replace(">fr</a>", ">en</a>").replace('title="Lire le site en français"', 'title="Read the site in English"');
if (open.length) throw new Error(`elements left open: ${open.map(([n]) => n)}`);

if (process.argv.includes("--print")) process.stdout.write(out);
else writeFileSync(new URL("fr.html", site), out);
