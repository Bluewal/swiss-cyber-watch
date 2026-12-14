# Swiss Cyber Watch

Swiss cyber news, incidents and official publications, collected every two hours. Original titles, links to the sources.

Live at **https://watch.lucienpannatier.ch** · made by Lucien Pannatier ([@Bluewall](https://x.com/Bluewall))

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
GitHub Actions (every 2 h) ──► collector/collect.py ──► site/data/*.json ──► commit if changed ──► Cloudflare Pages
```

A run that finds nothing new creates no commit, so it costs no Cloudflare Pages build (the free plan allows 500 builds a month per account).

`site/data/latest.json` holds the five most recent Swiss stories for the widget on [lucienpannatier.ch](https://lucienpannatier.ch). It is the only file served with a CORS header, for that origin only.

## Run locally

```sh
python3 -m unittest discover -s tests   # offline tests
python3 collector/collect.py            # fetch the feeds, write site/data/
python3 -m http.server -d site 8000     # open http://localhost:8000
```

## Cloudflare Pages settings

- Framework preset: none
- Build command: *(empty)*
- Build output directory: `site`
- Custom domain: `watch.lucienpannatier.ch`

## Adding or fixing a source

Add an entry to `collector/sources.json`. List several candidate URLs if unsure: the first that returns a valid feed is used. The "Sources and method" panel on the page shows which sources work.

## Licence

Code under the [MIT licence](LICENSE). Titles and linked articles belong to their publishers.
