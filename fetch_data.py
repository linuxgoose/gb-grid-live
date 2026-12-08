#!/usr/bin/env python3
"""Fetch open grid data and write the static files the site serves.

    python3 fetch_data.py                 # GB and Canada, into ./site
    python3 fetch_data.py --only gb       # GB only
    python3 fetch_data.py --only canada   # Canada only
    python3 fetch_data.py --out /srv/grid # write somewhere else

Every file is written atomically. If a region's core feed is down, its existing files are left as they
are. The exit status is non-zero only when nothing at all could be updated.
"""

import argparse
import os
import sys
from datetime import datetime, timezone

from gridlive import canada, gb
from gridlive.common import fetch_json, fetch_text, read_json, try_fetch, write_csv, write_json

HERE = os.path.dirname(os.path.abspath(__file__))


def run_gb(out, now):
    errors = []
    feeds = {key: try_fetch(fetch_json, url, errors) for key, url in gb.urls(now).items()}
    previous = read_json(os.path.join(out, "data.json"))
    try:
        data, api, csvs = gb.build(now, feeds, previous)
    except ValueError as e:
        print(f"GB: not publishing: {e}", file=sys.stderr)
        return False
    data["errors"] = errors
    write_json(os.path.join(out, "data.json"), data)
    for name, body in api.items():
        write_json(os.path.join(out, "api", name), body)
    for name, (rows, fields) in csvs.items():
        write_csv(os.path.join(out, "api", name), rows, fields)
    return True


def run_canada(out, now):
    errors = []
    raw = {
        "ieso_gen": try_fetch(fetch_text, canada.IESO_GEN, errors),
        "ieso_demand": try_fetch(fetch_text, canada.IESO_DEMAND, errors),
        "hq_gen": try_fetch(fetch_json, canada.HQ_GEN, errors),
        "hq_demand": try_fetch(fetch_json, canada.HQ_DEMAND, errors),
        "aeso": try_fetch(fetch_text, canada.AESO_CSD, errors),
    }
    previous = read_json(os.path.join(out, "canada.json"))
    data, csvs = canada.build(now, raw, previous)
    data["errors"] = errors + data["errors"]
    write_json(os.path.join(out, "canada.json"), data)
    write_json(os.path.join(out, "api", "canada.json"), {k: v for k, v in data.items() if k != "history"})
    for name, (rows, fields) in csvs.items():
        write_csv(os.path.join(out, "api", name), rows, fields)
    for e in data["errors"]:
        print(f"Canada: {e}", file=sys.stderr)
    return any(not p.get("stale") for p in data["provinces"])


CATALOGUE = {
    "description": (
        "Static open data published by GB Grid Live. No key needed; cross-origin requests are allowed. Paths are relative to the site root."
    ),
    "docs": "api-docs.html",
    "files": [
        {"path": "api/summary-cards.json", "region": "GB", "updates": "5m", "about": "Headline figures"},
        {
            "path": "api/generation-mix.json",
            "region": "GB",
            "updates": "5m",
            "csv": "api/generation-mix.csv",
            "about": "Latest generation by source, MW",
        },
        {"path": "api/generation-by-type.json", "region": "GB", "updates": "5m", "about": "Generation by group, MW"},
        {
            "path": "api/generation-24h.json",
            "region": "GB",
            "updates": "5m",
            "csv": "api/generation-24h.csv",
            "about": "Half-hourly generation, last 24 hours",
        },
        {
            "path": "api/carbon-forecast.json",
            "region": "GB",
            "updates": "5m",
            "csv": "api/carbon-forecast.csv",
            "about": "48-hour carbon intensity forecast and best windows",
        },
        {
            "path": "api/regional-intensity.json",
            "region": "GB",
            "updates": "5m",
            "csv": "api/regional-intensity.csv",
            "about": "Carbon intensity by region",
        },
        {"path": "api/actionable-insights.json", "region": "GB", "updates": "5m", "about": "Appliance and EV charging advice"},
        {"path": "data.json", "region": "GB", "updates": "5m", "about": "Everything the GB page uses"},
        {
            "path": "api/canada.json",
            "region": "CA",
            "updates": "15m",
            "csv": "api/canada.csv",
            "about": "Ontario, Quebec and Alberta snapshot",
        },
        {"path": "canada.json", "region": "CA", "updates": "15m", "about": "Canada snapshot plus 7 days of history"},
    ],
    "sources": gb.SOURCES
    + [
        {"name": f"{p['operator']} ({p['name']})", **{k: v for k, v in p.items() if k in ("source", "terms", "licence")}}
        for p in canada.PROVINCES.values()
    ],
}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", choices=["gb", "canada"])
    parser.add_argument("--out", default=os.path.join(HERE, "site"))
    args = parser.parse_args(argv)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    results = []
    write_json(os.path.join(args.out, "api", "index.json"), CATALOGUE)
    if args.only in (None, "gb"):
        results.append(run_gb(args.out, now))
    if args.only in (None, "canada"):
        results.append(run_canada(args.out, now))
    return 0 if any(results) else 1


if __name__ == "__main__":
    sys.exit(main())
