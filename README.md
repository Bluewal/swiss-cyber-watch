# Swiss Cyber Watch

Swiss cyber news, incidents and official publications, collected every two hours. Original titles, links to the sources.

Live at **https://swisscyberwat.ch** · made by [Lucien Pannatier](https://lucienpannatier.ch)

## What it does

- Reads RSS/Atom feeds from Swiss press, the federal administration and the Swiss security community ([`collector/sources.json`](collector/sources.json)).
- Keeps items whose title matches cyber keywords in French, German or English ([`collector/keywords.json`](collector/keywords.json)).
- Sorts them into incidents, law enforcement, advisories, policy and other with an AI model (see below), flags Swiss-related items, and groups near-identical headlines into one story.
- Adds aggregate ransomware figures for Switzerland from [ransomware.live](https://www.ransomware.live).
- Writes static JSON to `site/data/`, which a plain HTML page renders.

## Principles

- **Titles and links only.** No article text is copied. Titles stay in their original language.
- **No ransomware victim names.** Leak-site posts are extortion tools and often wrong. The collector reduces them to counts by week, group and sector before writing anything, and refuses to write any other field. Named incidents appear only when the press or an official source reports them.
- **No tracking.** No cookies, no analytics, no third-party scripts, fonts or images. A strict Content-Security-Policy is set in [`site/_headers`](site/_headers).
- **Small attack surface.** Static site, Python standard library only, GitHub Actions pinned by commit SHA with minimal permissions.

## Labels: AI model, keyword rules as fallback

Each new article's **title** is labelled once by `gpt-oss-120b` on Cloudflare Workers AI ([`collector/ai.py`](collector/ai.py)): one call per collection, at most 60 titles, newest first. The answer is stored with the article (`ai_category` in `items.json`), so rebuilds never call the model and labels do not drift. Only public titles are sent; the model writes nothing that is shown.

- **Swiss relevance, add only:** press articles that the rules do not mark as Swiss-related are asked once more, in a second call, whether their subject is Swiss (`ai_swiss`: yes / no / unsure). A *yes* adds the article to the Swiss-related ones; the model can never remove one (in the test of 2026-12-16 its 6 additions were right, but it also called 3 plainly Swiss titles "no"). Test it with the *AI shadow test*, test *swiss*.
- **Fallback model:** if Cloudflare retires or stops serving the main model (HTTP 400, 404 or 410), `@cf/meta/llama-4-scout-17b-16e-instruct` labels the articles for the rest of the run, and the healthchecks.io ping reports it so a new main model can be chosen with the *AI shadow test*. The Swiss question uses the main model only. Both models are in `MODELS` in `collector/ai.py`.
- **Fallback:** no token, quota reached, model retired or odd answer → the keyword rules ([`collector/keywords.json`](collector/keywords.json)) label the article, the run carries on, and the healthchecks.io ping reports the failure.
- **Corrections:** [`collector/corrections.json`](collector/corrections.json) always wins.
- **Cost:** within the Workers AI free allocation (10,000 Neurons a day); a few dozen titles a day use a small fraction of it.
- **Choosing or changing the model:** run the manual workflow *AI shadow test*, which changes nothing. Test *labels* ([`tools/ai_eval.py`](tools/ai_eval.py)) scores candidate models on the reference titles of `tests/titles.json` and lists every disagreement with the keyword rules; test *swiss* ([`tools/ai_swiss_eval.py`](tools/ai_swiss_eval.py)) lists the articles each model would add to Swiss-related; test *groups* ([`tools/ai_group_eval.py`](tools/ai_group_eval.py)) lists the stories the model would merge (not in use yet). On 2026-12-15, gpt-oss-120b made no false incident; Llama 4 Scout and GLM-4.7-Flash did. On 2026-12-16, Kimi K2.6 and Nemotron 3 were retired (and the large recent models need the paid Workers plan). Then change `MODELS` in `collector/ai.py`.
- **Secrets:** `CF_AI_TOKEN` (Cloudflare API token, *Workers AI* template) in the `cloudflare` environment; the account id is the `CLOUDFLARE_ACCOUNT_ID` variable.

## How it runs

```
GitHub Actions (every 2 h) ──► collector/collect.py ──► site/data/*.json
                                                           │ changed?
                                                           ├─► commit to the repo (history)
                                                           └─► wrangler pages deploy (Direct Upload)
```

The Cloudflare Pages project is **not** connected to this repository: the workflow uploads the `site` folder itself, and only when the data changed (or on a manual run, or when the page code changes). So data commits trigger no Git build, and the account's monthly build quota stays free for other sites.

`site/feed.xml` is an Atom feed of the latest 50 Swiss-related stories (one entry per story, linking to the original article), at https://swisscyberwat.ch/feed.xml.

`site/data/latest.json` holds the five most recent Swiss stories for the widget on [lucienpannatier.ch](https://lucienpannatier.ch). It is the only file served with a CORS header, for that origin only.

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
4. **Domain**: in Cloudflare, Workers & Pages → `swiss-cyber-watch` → Custom domains → `swisscyberwat.ch`. The former address, `watch.lucienpannatier.ch`, redirects to it (a Cloudflare redirect rule on the lucienpannatier.ch zone).

Wrangler is pinned in the workflow (`WRANGLER_VERSION`); the checkout action is pinned by commit SHA.

## Home screen icon

`site/manifest.webmanifest` lets phones add the dashboard to the home screen (no service worker: no offline mode, no background code). The icon is a radar over an Alpine ridge with a red ping. Small sizes use the browser-tab favicon (`site/favicon.svg`) as is; large ones are drawn by [`tools/icons.py`](tools/icons.py) (`pip install cairosvg`, then `python3 tools/icons.py`) with a sweep, an inner ring and a ping ring. The same script writes `site/mark.svg`, the drawing without its tile, shown beside the page title and in the social preview (`tools/og.py`). Tried and dropped: a Swiss map in dots (blurs at taskbar size), the Matterhorn (too heavy), a red dot in the top right corner (reads as a notification badge).

## Changelog

[`site/changelog.html`](site/changelog.html) lists, newest first, every change that affects what readers see or how the figures are counted (method, sources, labels, panels). Add an entry with such a change, in the same pull request. Technical changes stay in the git history only.

## Adding or fixing a source

First check the feed with the manual workflow *Check a feed* ([`tools/check_feed.py`](tools/check_feed.py)): it reads the URL exactly as the collector would, from a GitHub runner, and reports whether it is readable, how many entries pass the cyber filter and how many are Swiss. Then add an entry to `collector/sources.json`. List several candidate URLs if unsure: the first that returns a valid feed is used. The "Sources and method" panel on the page shows which sources work.

## Licence

Code under the [MIT licence](LICENSE). Titles and linked articles belong to their publishers.

Fonts in `site/fonts/` (same files as lucienpannatier.ch): [JetBrains Mono](https://github.com/JetBrains/JetBrainsMono) and [Space Mono](https://github.com/googlefonts/spacemono), both under the SIL Open Font License 1.1.
