# Swiss Cyber Watch

Swiss cyber news, incidents and official publications, collected every 30 minutes. Original titles, links to the sources.

**For** security teams, IT managers, journalists and anyone following cyber security in Switzerland: what was reported today, which Swiss organisations were hit, what the federal administration published, in French, German, Italian and English sources at once, without opening twenty sites. No tracking, no account, free.

Live at **https://swisscyberwat.ch** · made by [Lucien Pannatier](https://lucienpannatier.ch) · [propose a source](https://github.com/Bluewal/swiss-cyber-watch/issues/new?template=propose-a-source.yml)

[![The dashboard: key figures, the incident log and the map of the incidents](docs/screenshot.png)](https://swisscyberwat.ch)

## What it does

- Reads RSS/Atom feeds from Swiss press, the federal administration and the Swiss security community ([`collector/sources.json`](collector/sources.json)).
- Keeps items whose title matches cyber keywords in French, German, Italian or English ([`collector/keywords.json`](collector/keywords.json)).
- Sorts them into incidents, law enforcement, advisories, policy and other, flags Swiss-related items, names the organisation hit and finds the place, with an AI model and keyword rules as fallback (see below). Groups near-identical headlines into one story; an incident is grouped by the organisation hit, with its follow-ups for 90 days (one incident = one organisation), and a check after every run flags any story that breaks this rule.
- Adds aggregate ransomware figures for Switzerland from [ransomware.live](https://www.ransomware.live): its PRO API (free, a personal token in the secret `RANSOMWARE_LIVE_TOKEN`, no delay on new claims; non-commercial use with attribution under its terms), the legacy public API when the token is missing or the PRO API fails. Group names link to their profile on ransomware.live. Its terms forbid re-serving its data as an API or feed: an API of this site must leave the ransomware figures out.
- Writes static JSON to `site/data/`, which a plain HTML page renders.

## Principles

- **Titles and links only.** No article text is copied. Titles stay in their original language.
- **No ransomware victim names.** Leak-site posts are extortion tools and often wrong. The collector reduces them to counts by week, group and sector, and to each claim of the last 30 days as its date, group and sector, before writing anything; it refuses to write any other field. Links go to the group's page at ransomware.live, never to a claim's own page (whose address encodes the victim's name). Named incidents appear only when the press or an official source reports them.
- **No tracking.** No cookies, no analytics, no third-party scripts, fonts or images. The browser keeps a few things that never leave it: a session flag (the opening animation plays once per visit), the time of the previous visit (`scw-visit` in localStorage), so the page can mark what is new since then (it can be turned off on the About page). A strict Content-Security-Policy is set in [`site/_headers`](site/_headers).
- **Small attack surface.** Static site, Python standard library only, GitHub Actions pinned by commit SHA with minimal permissions.
- **The AI helps, nothing depends on it.** It never writes anything shown; names and places it gives are kept only if written in the source, except where an organisation hit is based (see Places); when it is unavailable, keyword rules take over and the site works as before.

## Labels: AI model, keyword rules as fallback

Each new article is asked **one question**, once, by DeepSeek V4.1 Flash on Cloudflare Workers AI ([`collector/ai.py`](collector/ai.py)): its category, whether its subject is Swiss, the place, and, for incidents, the organisation hit and whether it is one already hit in the last 90 days. The model reads the public **headline** and the outlet's **teaser** from its own feed; the category is decided on the headline alone (a teaser often adds background that is not what the article is about); the teaser helps to find the organisation's name and the place, and makes an article Swiss only when it says plainly that organisations, places or people in Switzerland are hit. The teaser is never stored or shown. One call per 20 articles, at most 60 a run, newest first. The answers are stored with the article (`ai_category`, `ai_swiss`, `ai_place`, `ai_target`, `ai_same` in `items.json`, with `ai_model`, the model that answered, and `ai_rev`, the version of the question (`QUESTION_REV` in `ai.py`, changed whenever the question changes)), so rebuilds never call the model and answers do not drift; the model writes nothing that is shown.

- **Swiss relevance, add only:** a *yes* (`ai_swiss`) adds an article to the Swiss-related ones; a *no* never removes one that the rules mark as Swiss.
- **Organisation hit:** copied as written (`ai_target`), kept only if it appears in the headline or the teaser (accents and case aside): the model can pick a name, never invent or translate one; none for vague targets ("several cantons") or people. Shown in bold first in the incident log. `corrections.json` sets or removes one (`"organisation": "<name>"` or `""`).
- **One incident = one organisation:** after the groupings, a Swiss incident story joins an earlier incident story on the same organisation that started within 90 days (`apply_follow_ups`). Same organisation: the names match (`ai_target`, one name equal to or contained in the other, legal forms and generic words aside; a name made only of place names, "Stadt Zürich", never joins), or, for an incident whose organisation the model did not name, the earlier organisation's whole name is in its headline ("Datendiebstahl bei Galaxus-Servicepartner"), or the model said so in its question, however the name is written (`ai_same`: each question lists the organisations of the incidents of the last 90 days, at most 30, and the model answers which one, if any, a new incident hits: "les tl" / "Transports publics lausannois"). The incidents figure counts incidents first reported in the period (`incident_started`); the log also lists follow-ups of earlier incidents, marked "since <date>" (first reported on an earlier day; whether the new article brings news is not judged). `"separate": true` in `corrections.json` makes an article a story of its own (no grouping by headline, name or organisation); `"same_as": "<URL of the other article>"` joins two by hand.
- **Places:** the map shows incident stories only; a story is on it where its headlines name a place (`site/data/places.json`: cities, cantons, organisations at their head office). When a headline names none, the place the model read in the headline or the teaser (`ai_place`, kept only if written there) is used: a place of `places.json` if it names one, else a Swiss municipality from [`collector/communes.json`](collector/communes.json) (swisstopo, 2,175 municipalities, a name shared by several never used; and the 26 cantons, at their capital), counted at the map place within 15 km or shown as a place of its own (`extra_places` in `stats.json`). When the headline and the teaser name no place, the model's **seat** of the organisation hit is used the same way (`ai_seat`: the municipality where it is based, from the model's own knowledge, asked only if it is certain; kept only from the main model, since gpt-oss-120b placed 11 of 23 known organisations wrong in a test where DeepSeek placed 21 right and none wrong). Incidents stored before the seat existed are asked once more, for the seat only.
- **Fallback model:** if the main model fails for any reason (retired, error, credits used up), `gpt-oss-120b` answers for the rest of the run, and the healthchecks.io ping reports it. Both models are in `UNIFIED_MODELS` in `collector/ai.py`.
- **Fallback:** no token, both models failing or odd answer → the keyword rules ([`collector/keywords.json`](collector/keywords.json)) label the article, the run carries on, the article is asked again on the next run, and the healthchecks.io ping reports the failure.
- **Corrections:** [`collector/corrections.json`](collector/corrections.json) always wins. The site owner corrects through an issue form (*Correction*, [`.github/ISSUE_TEMPLATE/correction.yml`](.github/ISSUE_TEMPLATE/correction.yml)): [`tools/apply_correction.py`](tools/apply_correction.py) checks it (the article is on the site, the values are allowed, the incident to join is one) and writes one line, run by [`correction.yml`](.github/workflows/correction.yml) for the owner's issues only; reopening the issue takes it out. Nothing is deployed: the next collection applies it, or at once with *Apply now*. A push that changes only the collector or its corrections rebuilds the data without redeploying the site.
- **Cost, capped:** every call goes through the Cloudflare **AI Gateway** `default` with *Unified Billing*: requests are paid from prepaid credits, with no automatic top-up, so the AI can never cost more than the credits left; a gateway spend policy caps it per month, and `CALL_BUDGET` caps the calls of one run (a bug cannot loop). The token can only call the gateway, never Workers AI directly (see *Secrets*). About 30 Neurons per article: about 0.10 to 0.15 USD a month.
- **Choosing or changing the model:** run the manual workflow *AI shadow test*, which changes nothing. Test *unified* ([`tools/ai_unified_eval.py`](tools/ai_unified_eval.py)) asks each model the collector's question on every stored article (oldest first, with the incidents the site had before) and on the reference titles of `tests/titles.json`, and lists every difference with the site: categories, Swiss, organisations, places, same organisation. On 2026-12-16, DeepSeek V4.1 Flash got 28 of 28 reference titles right with no false incident; gpt-oss-120b 26, also with none. Test *reference* ([`tools/ai_reference_eval.py`](tools/ai_reference_eval.py)), the default, scores each model on the 100 headlines of [`tests/reference.json`](tests/reference.json), answers checked by hand (two accepted for true borderline cases), and lists every miss; on 2026-12-17: DeepSeek V4.1 Flash 89/100, gpt-oss-120b 81/100, no error on clear Swiss incidents for DeepSeek. Test *cases* ([`tools/ai_cases_eval.py`](tools/ai_cases_eval.py)) asks again the articles corrected by hand: would the question as it is now have avoided each correction (18.12.2026: 10 of 13)? Test *available* ([`tools/ai_models_probe.py`](tools/ai_models_probe.py)) sends one tiny request to every Workers AI chat model: the documentation keeps retired models (HTTP 410). The reference test runs several times with *repeats*: one run varies by 2 to 3 points. A question split in two (classify, then incidents only) was tried on 18.12.2026 and dropped: 87.3 against 89.0. Then change `UNIFIED_MODELS` in `collector/ai.py`. Test *hq* ([`tools/ai_hq_eval.py`](tools/ai_hq_eval.py)) asks the seat alone of every organisation named, scored against the places the site already has; on 2026-12-17: DeepSeek 21 right, 0 wrong, 2 null of 23; gpt-oss-120b 11 right, 11 wrong.
- **Secrets:** `CF_AIG_TOKEN` (Cloudflare API token with *AI Gateway Run* only, sent to the gateway's own endpoint: it cannot call Workers AI directly, whose standard billing has no cap) in the `cloudflare` environment; the account id is the `CLOUDFLARE_ACCOUNT_ID` variable.

## How it runs

The site and its data are separate: the page code is deployed when it changes, the data is published after every collection, without a deploy.

```
Cloudflare cron Worker (17,47 * * * *) ──► GitHub Actions "Collect and deploy"
                                             │
                                             ▼
                              collector/collect.py ──► site/data/*.json, site/feed*.xml
                                                        ├─► commit to the repo, when the data changed (history, source of truth)
                                                        └─► tools/kv_sync.py ──► Workers KV (changed files only)

Visitor ──► swisscyberwat.ch ──► Cloudflare Pages: HTML, CSS, JS (deployed on code changes, and once a day)
                                └─► /data/*, /feed*.xml ──► Pages Function functions/[[path]].js ──► Workers KV
                                                             (falls back on the copy in the last deploy)
```

The collector, in `collector/` (Python, standard library only):

| File | Role |
|---|---|
| `collect.py` | Reads the feeds and runs every step in order (`run`), then writes the files. |
| `ai.py` | The one question asked of the AI model per article (category, Swiss, organisation, place). |
| `stories.py` | Groups articles into stories: one incident = one organisation hit. |
| `places.py` | Places named in headlines (`places.json`) and the ones the AI model read. |
| `external.py` | Ransomware.live (aggregates only), Cloudflare Radar. |
| `outputs.py` | The files the site reads: stats, history, periods, summary, Atom feeds. |
| `common.py` | Shared helpers: paths, text, dates, fetching. |

Every week, a read-only check of everything worth looking at: [`docs/CHECKS.md`](docs/CHECKS.md) (with `tools/weekly_check.py`, and `tools/page_check.py` for the figures the page shows).

- **Rhythm.** The clock starts a run every 30 minutes. Each source is read at its own rhythm, `every` in [`collector/sources.json`](collector/sources.json) (default 30 minutes): the outlets that often refuse automated readers (the Netzmedien group, IT Magazine, The Local) are read every two hours, as before; Ransomware.live and Cloudflare Radar too. The rule is stateless (`due()` in `collect.py`: runs are numbered by 30-minute slots), so a missed run only delays a source to its next slot. A source that is not due keeps its last status.
- **Data in KV.** After every run, [`tools/kv_sync.py`](tools/kv_sync.py) writes the changed files to the KV namespace (a `manifest` key holds their hashes; every file once a day and after a code push). The Pages Function serves them at the same URLs, with an ETag (a 304 when unchanged), `no-cache` for the data and five minutes for the feeds, the site's security headers, and the CORS header of `latest.json`. It answers only those paths (`site/_routes.json`): every other file is static.
- **Fallbacks.** No KV binding, missing key, KV down or the daily Functions limit reached (Pages fails open): the copy of the data in the last deploy is served, at most a day old (the 03:17 UTC run deploys every day). `X-Data-Source: kv` or `deploy` says which. A KV write failure turns the healthchecks.io ping red. Without the `KV_NAMESPACE_ID` variable, the workflow works as before KV: it deploys when the data changed.
- **Live page.** An open page checks `data/meta.json` every 5 minutes while visible, and on return to the tab, and redraws with the new data at a quiet moment (scrolled to the top, left alone for a minute, or in a background tab); after a day open, it reloads.
- **Plan and cost.** GitHub Actions is free for public repositories. Cloudflare: the Workers Paid plan (5 USD a month), needed for the AI model and the AI Gateway's Unified Billing; everything else stays far within its included usage: about 48 runs a day, KV writes far below 1,000 a day (meta.json plus the changed files), Workers requests only for data requests, not for pages, and Pages deploys about once a day plus code changes. A Workers spend limit (Billing → Spend limits) blocks usage beyond a few dollars, so a flood of requests cannot run up a bill; the AI is capped by its prepaid credits.

The Cloudflare Pages project is **not** connected to this repository: the workflow uploads the `site` folder and the `functions` folder itself (Direct Upload). So data commits trigger no Git build.

`site/feed.xml` is an Atom feed of the latest 50 Swiss-related stories (one entry per story, linking to the original article), at https://swisscyberwat.ch/feed.xml. Each entry has `published`, when the story began, and `updated`, its latest article: a reader can tell a new story from news on an earlier one. `site/feed-incidents.xml` keeps the incident stories only. `site/feed-claims.xml` lists the ransomware claims against Swiss organisations of the last 30 days, without victims: when, which group, which sector, a link to the group's page at the source.

`site/data/latest.json` holds the five most recent Swiss stories for the widget on [lucienpannatier.ch](https://lucienpannatier.ch). It is the only file served with a CORS header, for that origin only.

## When something breaks

Every failure has a fallback, so the site keeps working; this table says where to look and what to do.

| Symptom | Where to look | What to do |
|---|---|---|
| healthchecks.io: *AI main model failed, fallback … used* | the run log of *Collect and deploy* (the `ai` line) | `HTTP 429` or `402`: the AI Gateway credits or its monthly policy are used up; add credits (AI Gateway → `default`). `HTTP 400/404/410`: Cloudflare retired the model; run *AI shadow test* (test *unified*, models to compare) and change `UNIFIED_MODELS` in `collector/ai.py`. |
| healthchecks.io: *AI labels failed … keyword rules used instead* | same | Both models fail: same as above. `HTTP 401/403`: the `CF_AIG_TOKEN` token was deleted or lost its permission; check with *AI shadow test*, test *gateway-auth*. Articles not answered are asked again on the next run. |
| healthchecks.io: *only N/M news sources working* | the "Sources and method" table on the page | Several outlets failing at once is usually GitHub's network or a short outage: wait a run. If one outlet stays red for a day, test its feed with *Check a feed* and fix its URL in `collector/sources.json`. |
| Badge stays *degraded* | same table | Under 90 % of sources working, or the federal administration's feed down: as above. |
| Sources table: ransomware.live working, with *PRO API: HTTP 401/403* in its error | the `ransomware` line of the run log | The PRO token (`RANSOMWARE_LIVE_TOKEN`) is revoked or wrong; the legacy API keeps the figures going. Create a new token at my.ransomware.live and replace the secret. |
| healthchecks.io: *Cloudflare Radar data is N days old* | the `cloudflare-radar` line of the run log | `RADAR_API_TOKEN` expired or lacks *Account → Radar → Read*. |
| healthchecks.io: no ping at all, or the data stops moving | Actions → *Collect and deploy*; Workers & Pages → `swiss-cyber-watch-cron` | A failed run: read its log, then *Run workflow* by hand. No run at all: the clock Worker (its cron trigger, or its `GH_TOKEN` secret, a fine-grained GitHub token with *Actions: Read and write*, which may have expired). |
| The page shows old data | `curl -sI https://swisscyberwat.ch/data/meta.json` | `X-Data-Source: deploy` means KV is not read: check the `DATA` binding of the Pages project and the `KV_NAMESPACE_ID` variable. |
| Cloudflare budget alert or spend-limit email | Billing → Billable usage | See which product grew. Requests on `/data/*`: a flood (add a WAF rate limiting rule). Workers AI or KV with no reason: a token may have leaked; delete it at once (My Profile → API Tokens), then create a new one and update the GitHub secret. A Workers spend limit, once reached, blocks the data function until the next billing period. |
| A wrong label, Swiss flag, organisation, place or grouping | the article on the page | Add a line to [`collector/corrections.json`](collector/corrections.json) (`category`, `swiss`, `organisation`, `separate`, `same_as`, `hide`). |
| GitHub issue *unplaced* | the issue | The incident names no known place: add the place or the organisation to `site/data/places.json`, or close the issue as *not planned* if no place is right. |

## Run locally

```sh
python3 -m unittest discover -s tests   # offline tests
python3 collector/collect.py            # fetch the feeds, write site/data/
python3 -m http.server -d site 8000     # open http://localhost:8000
```

## Deployment setup

1. **Cloudflare API token**: My Profile → API Tokens → Create Token → Custom token, with the single permission *Account → Cloudflare Pages → Edit*, limited to your account. Optionally restrict it to GitHub's IP ranges and give it an expiry date.
2. **GitHub environment**: Settings → Environments → New environment `cloudflare`. Deployment branches: `main` only. Add the secret `CLOUDFLARE_API_TOKEN` and the variable `CLOUDFLARE_ACCOUNT_ID`.
3. **First deploy**: Actions → *Collect and deploy* → Run workflow. It creates the Pages project `swiss-cyber-watch` if needed.
4. **Live data (Workers KV)**: Workers & Pages → KV → Create namespace `swiss-cyber-watch-data`, copy its id. In GitHub, environment `cloudflare`: add the variable `KV_NAMESPACE_ID`. Give the `CLOUDFLARE_API_TOKEN` token a second permission, *Account → Workers KV Storage → Edit*. In the Pages project: Settings → Bindings → Add → KV namespace, variable name `DATA`, namespace `swiss-cyber-watch-data`, for Production. Then run *Collect and deploy* once by hand. Check: `curl -sI https://swisscyberwat.ch/data/meta.json` shows `X-Data-Source: kv`.
5. **AI model**: Workers Paid plan. AI → AI Gateway → create the gateway `default`; in its Settings, turn on *Unified Billing* for Workers AI; add prepaid credits, with automatic top-up off (optionally a spend policy per month). Create a token with the single permission *Account → AI Gateway → Run* and add it as the secret `CF_AIG_TOKEN` in the `cloudflare` environment. Check with the manual workflow *AI shadow test*, test *gateway-auth*. Without it, the keyword rules label the articles.
6. **Clock**: Workers & Pages → `swiss-cyber-watch-cron` → Settings → Triggers → Cron: `17,47 * * * *`, and `45 5,6 * * *` for the morning digest on X (07:45 in Zurich, every day). Code: [`tools/cron-worker/worker.js`](tools/cron-worker/worker.js).
7. **Domain**: in Cloudflare, Workers & Pages → `swiss-cyber-watch` → Custom domains → `swisscyberwat.ch`. The former address, `watch.lucienpannatier.ch`, redirects to it (a Cloudflare redirect rule on the lucienpannatier.ch zone).

8. **Morning digest on X** (optional): at [console.x.com](https://console.x.com), signed in as @SwissCyberWatch: pay-per-use credits with a spending limit, then an app with OAuth 2.0 user authentication, type *Web App* (confidential client), permission *Read and write*, callback URL `https://swisscyberwat.ch/`. In the GitHub environment `cloudflare`, add the secrets `X_CLIENT_ID` and `X_CLIENT_SECRET`. Then, once, on your computer: `X_CLIENT_ID=… X_CLIENT_SECRET=… python3 tools/x_digest.py --authorize`, and add the refresh token it prints as the secret `X_REFRESH_TOKEN` (used once: the next ones are kept in KV, key `x/refresh-token`, never served by the site). The workflow *Morning digest on X* then posts every morning; the repository variable `X_DIGEST` set to `off` stops it at once (kill switch: the post is only shown in the run's summary). A manual run is a dry run unless *dry run* is unticked. Code: [`tools/x_digest.py`](tools/x_digest.py).

Wrangler is pinned in the workflow (`WRANGLER_VERSION`); the checkout action is pinned by commit SHA.

## The page

- **Period.** 7 days by default, the same for every reader (not remembered): the week is what a control centre shows first; 30 and 90 days give the context. The ransomware tile counts 30 days at least (90 in the 90-day view): claims come in bursts, often weeks after the attack, so a week says little; its badge says so. On a full map, the places with the most recent incident keep their names first.
- **Dark only.** One palette, in CSS variables at the top of `style.css`; charts use the same variables (`C` in `app.js` holds `var(--…)`), and [`tests/test_site_colors.py`](tests/test_site_colors.py) fails on a colour written straight into a rule. Controls have an outline of at least 3:1 (WCAG 1.4.11). A light theme was tried on 19.12.2026 and removed the same day: it did not reach the dark theme's readability without changing the layout; to be looked at again if readers ask.
- **Map.** Incidents only, by place. The grid glows around each place (`--lit` on the dots, from distance and the age of the latest incident: full in the last 24 hours, faded at 14 days or the start of a shorter period); the legend's gradient says how. On a full map, the places with the most recent incident keep their names first. With a mouse, the incident log and the map answer each other (an incident brings its places forward and steps the other places back; a place lights its incidents). On a phone, the map runs from edge to edge of the screen, names keep about 11 px on screen (fewer of them when room is short, the most recent first), and the places sit on one row that slides sideways. When the map first comes into view, a radar needle turns once around the middle of the country, with range rings as on the logo; the dots appear behind it and each place hit answers with one echo as it passes; as the needle completes its turn, the heat around the places warms up (their animation delay is their angle; once per visit, not with reduced motion).
- **Ransomware.** Weeks of claims over twice the median week (and at least 5) are red; when the latest weeks are, a line above the chart says how many claims, the usual week, and the group behind at least 40 % of them, with its profile. The latest five claims (date, group, sector; "new" since the previous visit) replace the sectors list; the tile says "+N new". No victim names: the arrow opens the group's claims at the source.
- **Status and charts.** A hairline under "updated" fills from the last collection to the next one (a CSS animation started once per run; hidden when no run is announced). Charts keep the day under the mouse bright and dim the others; the key-figure bars rise as they are drawn (not on live updates).
- **Link to an incident.** `#incident-<organisation>-<id>` (the first 8 characters of one of its articles' ids, so the link survives regrouping) opens the page on that story: the period is chosen, the story opened and marked, its place answers on the map. *copy link* in an opened story shares it (the share sheet on a phone).
- **Cache.** The deploy step gives `style.css`, `app.js` and `about.js` a content hash in their URL (`?v=…`) on every page and checks it, so a browser never keeps an old copy after a deploy.

## Home screen icon

`site/manifest.webmanifest` lets phones add the dashboard to the home screen (no service worker: no offline mode, no background code). The icon is a radar over an Alpine ridge with a red ping. Small sizes use the browser-tab favicon (`site/favicon.svg`) as is; large ones are drawn by [`tools/icons.py`](tools/icons.py) (`pip install cairosvg`, then `python3 tools/icons.py`) with a sweep, an inner ring and a ping ring. The same script writes `site/mark.svg`, the drawing without its tile, shown beside the page title and in the social preview (`tools/og.py`). Tried and dropped: a Swiss map in dots (blurs at taskbar size), the Matterhorn (too heavy), a red dot in the top right corner (reads as a notification badge).

## Changelog

[`site/changelog.html`](site/changelog.html) lists, newest day first and within a day NEW, then CHANGED, then FIXED, every change that affects what readers see or how the figures are counted (method, sources, labels, panels). Add an entry with such a change, in the same pull request. Technical changes stay in the git history only.

## Adding or fixing a source

First check the feed with the manual workflow *Check a feed* ([`tools/check_feed.py`](tools/check_feed.py)): it reads the URL exactly as the collector would, from a GitHub runner, and reports whether it is readable, how many entries pass the cyber filter and how many are Swiss. Then add an entry to `collector/sources.json`. List several candidate URLs if unsure: the first that returns a valid feed is used. When an outlet's cyber stories are spread over several sections, list the extra section feeds under `also`: they are all read, after the first working URL, and the same article in two sections is kept once. The "Sources and method" panel on the page shows which sources work.

## Licence

Code under the [MIT licence](LICENSE). Titles and linked articles belong to their publishers.

Municipalities in `collector/communes.json`: swissBOUNDARIES3D, © swisstopo (free geodata), via [cividi/ch-municipalities](https://github.com/cividi/ch-municipalities).

Fonts in `site/fonts/` (same files as lucienpannatier.ch): [JetBrains Mono](https://github.com/JetBrains/JetBrainsMono) and [Space Mono](https://github.com/googlefonts/spacemono), both under the SIL Open Font License 1.1.
