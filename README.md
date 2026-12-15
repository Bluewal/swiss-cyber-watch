# Swiss Cyber Watch

Swiss cyber news, incidents and official publications, collected every two hours. Original titles, links to the sources.

Live at **https://swisscyberwat.ch** · made by [Lucien Pannatier](https://lucienpannatier.ch)

## What it does

- Reads RSS/Atom feeds from Swiss press, the federal administration and the Swiss security community ([`collector/sources.json`](collector/sources.json)).
- Keeps items whose title matches cyber keywords in French, German or English ([`collector/keywords.json`](collector/keywords.json)).
- Sorts them into incidents, law enforcement, advisories, policy and other, flags Swiss-related items, and groups near-identical headlines into one story.
- Adds aggregate ransomware figures for Switzerland from [ransomware.live](https://www.ransomware.live).
- Writes static JSON to `site/data/`, which a plain HTML page renders.

## Principles

- **Titles and links only.** No article text is copied. Titles stay in their original language.
- **No ransomware victim names.** Leak-site posts are extortion tools and often wrong. The collector reduces them to counts by week, group and sector before writing anything, and refuses to write any other field. Named incidents appear only when the press or an official source reports them.
- **No tracking.** No cookies, no analytics, no third-party scripts, fonts or images. A strict Content-Security-Policy is set in [`site/_headers`](site/_headers).
- **Small attack surface.** Static site, Python standard library only, GitHub Actions pinned by commit SHA with minimal permissions.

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

## Adding or fixing a source

Add an entry to `collector/sources.json`. List several candidate URLs if unsure: the first that returns a valid feed is used. The "Sources and method" panel on the page shows which sources work.

## Licence

Code under the [MIT licence](LICENSE). Titles and linked articles belong to their publishers.

Fonts in `site/fonts/` (same files as lucienpannatier.ch): [JetBrains Mono](https://github.com/JetBrains/JetBrainsMono) and [Space Mono](https://github.com/googlefonts/spacemono), both under the SIL Open Font License 1.1.
