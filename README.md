# GB Grid Live

A fast, static dashboard of live electricity data for **Great Britain** and **Canada** (Ontario, Québec and Alberta), built entirely from open data and republished as open data.

## What it shows

**Great Britain** (`site/index.html`)
- Generation by source and type, including local (embedded) wind and solar, demand, frequency, wholesale price and carbon intensity.
- The last 24 hours, half-hourly, as a stacked chart.
- NESO's 48-hour carbon intensity forecast, with the lowest-carbon 1, 2 and 4-hour windows (used for the EV charging planner).
- Carbon intensity for the 14 distribution network regions.
- Energy flow (Sankey), 7 days of price against carbon intensity, interconnector flows, 24h/week/month averages and notable records.

**Canada** (`site/canada.html`)
- Generation by fuel, demand, zero-carbon share and estimated carbon intensity for each province, plus combined totals.
- Up to 7 days of history per province.

**Open data** (`site/api-docs.html`): every figure as static JSON and CSV under `/api/`, listed in `/api/index.json`.

## Sources

| Region | Source | What | Terms |
| --- | --- | --- | --- |
| GB | [Elexon BMRS](https://bmrs.elexon.co.uk/) | Generation (FUELINST), demand (INDO), price, frequency | [BMRS licence](https://www.elexon.co.uk/bsc/data/balancing-mechanism-reporting-agent/copyright-licence-bmrs-data/) |
| GB | [Carbon Intensity API](https://carbonintensity.org.uk/) | National, regional and forecast intensity | CC BY 4.0 |
| GB | [NESO Data Portal](https://www.neso.energy/data-portal) | Embedded wind | [NESO Open Licence](https://www.neso.energy/data-portal/neso-open-licence) |
| GB | [Sheffield Solar PV_Live](https://www.solar.sheffield.ac.uk/pvlive/) | Solar generation | |
| ON | [IESO public reports](https://www.ieso.ca/en/Power-Data) | Generator output by fuel, demand | [Terms](https://www.ieso.ca/en/Terms-of-Use) |
| QC | [Hydro-Québec open data](https://donnees.hydroquebec.com/) | Production by source, demand | CC BY-NC 4.0 |
| AB | [AESO Current Supply Demand](http://ets.aeso.ca/) | Generation by fuel, interchange, demand | [Terms](https://www.aeso.ca/legal/) |

Canadian operators don't publish carbon intensity, so it's estimated from the mix with IPCC AR5 lifecycle emission factors (see `gridlive/common.py`).

## How it works

```
fetch_data.py           entry point: fetches the feeds and writes site/data.json, site/canada.json and site/api/*
gridlive/common.py      safe fetching (HTTPS only, size and time limits), atomic writes, emission factors
gridlive/gb.py          GB feeds → published data (pure functions over decoded responses)
gridlive/canada.py      Canadian feeds → published data
site/                   the whole public website: HTML, CSS, JS (Plotly from its CDN, with an integrity hash)
tests/                  pytest, against real responses saved in tests/fixtures/
```

Only `site/` is ever published. The fetcher uses the Python standard library alone.

## Local development

```bash
python3 fetch_data.py            # fetch live data into site/
python3 scripts/serve.py         # http://localhost:8097
```

```bash
pip install -r requirements-dev.txt
pytest -q && ruff check .
```

## Deployment: GitHub Pages and Actions

`.github/workflows/pages.yml` runs every 5 minutes (GitHub runs schedules on a best-effort basis, so expect 5 to 15), and on every push to `master`. It reads the previous `data.json` and `canada.json` back from the live site (so records and Canada's history carry over), fetches fresh data, and publishes `site/` to GitHub Pages.

One-off setup:

1. **Settings → Pages → Build and deployment → Source: GitHub Actions.**
2. For a custom domain, add it under **Settings → Pages → Custom domain**, point a `CNAME` record at `<owner>.github.io`, and tick **Enforce HTTPS**. Then set the repository variable `SITE_URL` (**Settings → Secrets and variables → Actions → Variables**) to `https://your.domain` (no trailing slash).
3. Run **Actions → Update data and publish → Run workflow** once.

Things to know:
- GitHub Pages from a private repository needs a paid plan, and a schedule this frequent uses about 17,000 Actions minutes a month (two short jobs, each billed as a whole minute, about 8,600 times), which only public repositories get free. Make the repository public, or reduce the schedule.
- GitHub turns off scheduled workflows in public repositories after 60 days without commits; re-enable it from the Actions tab if that happens.
- Pages can't send custom HTTP headers, so the Content-Security-Policy is a `<meta>` tag in each page. Pages already allows cross-origin requests to every file.

## CI

`.github/workflows/ci.yml` runs on every pull request and push: tests and lint on Python 3.10 and 3.13, a JavaScript syntax check, and three jobs that warn without blocking: **secrets** (gitleaks), **sast** (bandit and zizmor, for the workflows) and **vulnerabilities** (pip-audit).

`.github/workflows/monitor.yml` checks the live site hourly once `SITE_URL` is set: pages load, data is fresh, and nothing outside `site/` is served. A failed run emails you.

## Working with Claude

Issues labelled `ai-ready` are picked up by a scheduled Claude Code agent that implements them and opens a pull request for review. A weekly security audit opens draft pull requests labelled `security-audit`. See `CLAUDE.md` for the conventions both follow.

## Disclaimer

Unofficial. Figures are provided as-is with no guarantee of accuracy or availability; don't use them for trading or anything safety-critical.
