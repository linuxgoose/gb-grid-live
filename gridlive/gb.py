"""Great Britain: live generation, demand, price, carbon intensity (current, 48h forecast, regional) and solar.

Sources (all open data):
- Elexon BMRS (Insights Solution): FUELINST generation by fuel, INDO demand, market index price, frequency.
- NESO Carbon Intensity API: national and regional intensity, 48-hour forecast.
- NESO Data Portal: embedded wind (generation that sits on local networks, invisible to FUELINST).
- Sheffield Solar PV_Live: national solar generation estimate.
"""

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .common import iso, parse_iso

LONDON = ZoneInfo("Europe/London")

ELEXON = "https://data.elexon.co.uk/bmrs/api/v1"
CARBON = "https://api.carbonintensity.org.uk"
PVLIVE = "https://api.solar.sheffield.ac.uk/pvlive/api/v4/gsp/0"
NESO_DEMAND_RESOURCE = "177f6fa4-ae49-4182-81ea-0c6b35f26ca6"
NESO_DATASTORE = "https://api.neso.energy/api/3/action/datastore_search"

SOURCES = [
    {
        "name": "Elexon BMRS",
        "url": "https://bmrs.elexon.co.uk/",
        "terms": "https://www.elexon.co.uk/bsc/data/balancing-mechanism-reporting-agent/copyright-licence-bmrs-data/",
    },
    {"name": "NESO Carbon Intensity API", "url": "https://carbonintensity.org.uk/", "licence": "CC BY 4.0"},
    {
        "name": "NESO Data Portal",
        "url": "https://www.neso.energy/data-portal",
        "terms": "https://www.neso.energy/data-portal/neso-open-licence",
    },
    {"name": "Sheffield Solar PV_Live", "url": "https://www.solar.sheffield.ac.uk/pvlive/"},
]

FUEL_MAP = {
    "CCGT": "gas",
    "OCGT": "gas",
    "COAL": "coal",
    "NUCLEAR": "nuclear",
    "WIND": "wind",
    "NPSHYD": "hydro",
    "PS": "pumped",
    "BIOMASS": "biomass",
    "OIL": "other",
    "OTHER": "other",
    "INTFR": "int_france",
    "INTIFA2": "int_france",
    "INTELEC": "int_france",
    "INTIRL": "int_ireland",
    "INTEW": "int_ireland",
    "INTGRNL": "int_ireland",
    "INTNED": "int_netherlands",
    "INTNEM": "int_belgium",
    "INTNSL": "int_norway",
    "INTVKL": "int_denmark",
}
KEYS = [
    "coal",
    "gas",
    "nuclear",
    "wind",
    "hydro",
    "pumped",
    "biomass",
    "solar",
    "other",
    "int_france",
    "int_ireland",
    "int_netherlands",
    "int_belgium",
    "int_norway",
    "int_denmark",
]
INTERCONNECTORS = [k for k in KEYS if k.startswith("int_")]
ZERO_CARBON_KEYS = ("wind", "solar", "hydro", "nuclear")
GROUPS = {
    "Fossil fuels": ("gas", "coal"),
    "Renewables": ("wind", "solar", "hydro"),
    "Other sources": ("nuclear", "biomass", "other"),
    "Interconnectors": tuple(INTERCONNECTORS),
    "Storage": ("pumped",),
}

DEFAULT_RECORDS = {
    "highest_wind_gw": {"value": 21.8, "date": "Dec 2023"},
    "highest_zero_carbon_pc": {"value": 87.6, "date": "Jan 2023"},
    "lowest_fossil_fuel_pc": {"value": 2.4, "date": "Apr 15, 2024"},
    "lowest_carbon_intensity": {"value": 18, "date": "Apr 15, 2024"},
    "longest_coal_free_days": {"value": 46, "date": "Spring 2023"},
}


def empty_mix():
    return {k: 0 for k in KEYS}


# ---------------------------------------------------------------------------------------------------------
# URLs


def fmt(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def urls(now):
    month_ago = now - timedelta(days=30)
    week_ago = now - timedelta(days=7)
    freq_from = now - timedelta(minutes=15)
    return {
        "fuelinst": f"{ELEXON}/datasets/FUELINST/stream?publishDateTimeFrom={fmt(month_ago)}&publishDateTimeTo={fmt(now)}",
        "indo": f"{ELEXON}/datasets/INDO?publishDateTimeFrom={fmt(now - timedelta(hours=3))}&publishDateTimeTo={fmt(now)}",
        "price": f"{ELEXON}/balancing/pricing/market-index?from={fmt(week_ago)}&to={fmt(now)}&dataProviders=APXMIDP",
        "frequency": f"{ELEXON}/system/frequency/stream?publishDateTimeFrom={fmt(freq_from)}&publishDateTimeTo={fmt(now)}",
        "intensity": f"{CARBON}/intensity",
        "intensity_week": f"{CARBON}/intensity/{week_ago.strftime('%Y-%m-%dT%H:%MZ')}/{now.strftime('%Y-%m-%dT%H:%MZ')}",
        "forecast": f"{CARBON}/intensity/{now.strftime('%Y-%m-%dT%H:%MZ')}/fw48h",
        "regional": f"{CARBON}/regional",
        "pvlive": f"{PVLIVE}?start={fmt(month_ago)}&end={fmt(now)}",
        "embedded": (
            # include_total=false: the datastore fails with 409 when asked to count a field-limited query.
            f"{NESO_DATASTORE}?resource_id={NESO_DEMAND_RESOURCE}&limit=2500&include_total=false"
            "&fields=_id,SETTLEMENT_DATE,SETTLEMENT_PERIOD,EMBEDDED_WIND_GENERATION"
            "&sort=SETTLEMENT_DATE%20desc,SETTLEMENT_PERIOD%20desc"
        ),
    }


# ---------------------------------------------------------------------------------------------------------
# Parsers: pure functions over the decoded feeds, so they can be tested against saved fixtures.


def fuelinst_by_time(items):
    """{startTime: {source: MW}} from FUELINST items (5-minute instantaneous outturn)."""
    times = {}
    for item in items or []:
        t = parse_iso(item.get("startTime"))
        source = FUEL_MAP.get(item.get("fuelType"))
        if t is None or source is None:
            continue
        try:
            gen = int(item.get("generation") or 0)
        except (TypeError, ValueError):
            continue
        times.setdefault(t, empty_mix())[source] += gen
    return times


def average_mix(mixes):
    mixes = list(mixes)
    out = empty_mix()
    if not mixes:
        return out
    for m in mixes:
        for k, v in m.items():
            out[k] += v
    return {k: round(v / len(mixes)) for k, v in out.items()}


def settlement_start(date_str, period):
    """UTC start of a GB settlement period. Periods count half-hours from local midnight, so clock-change
    days have 46 or 50 of them; counting from midnight in UTC handles that."""
    d = datetime.strptime(str(date_str)[:10], "%Y-%m-%d").replace(tzinfo=LONDON)
    return d.astimezone(timezone.utc) + timedelta(minutes=30 * (int(period) - 1))


def half_hour(dt):
    return dt.replace(minute=0 if dt.minute < 30 else 30, second=0, microsecond=0)


def embedded_wind_series(neso):
    """{half-hour start: MW} of embedded wind from the NESO demand dataset (actuals and NESO's forecast)."""
    out = {}
    records = ((neso or {}).get("result") or {}).get("records") or []
    for r in records:
        try:
            t = settlement_start(r["SETTLEMENT_DATE"], r["SETTLEMENT_PERIOD"])
            out[t] = int(r.get("EMBEDDED_WIND_GENERATION") or 0)
        except (KeyError, TypeError, ValueError):
            continue
    return out


def pvlive_series(pv):
    """{half-hour start: MW} from PV_Live. PV_Live stamps each value with the END of its half-hour."""
    out = {}
    for row in (pv or {}).get("data") or []:
        try:
            end = parse_iso(row[1])
            mw = row[2]
        except (IndexError, TypeError):
            continue
        if end is None or mw is None:
            continue
        out[end - timedelta(minutes=30)] = max(0, round(float(mw)))
    return out


def latest_value(series, at):
    """Value for the half-hour containing `at`, else the latest one before it."""
    slot = half_hour(at)
    if slot in series:
        return series[slot]
    past = [t for t in series if t <= at]
    return series[max(past)] if past else 0


def mean_over(series, start, end):
    vals = [v for t, v in series.items() if start <= t <= end]
    return round(sum(vals) / len(vals)) if vals else 0


def latest_demand(indo):
    rows = [r for r in (indo or {}).get("data") or [] if r.get("demand") is not None]
    if not rows:
        return None, None
    r = max(rows, key=lambda r: r.get("startTime") or "")
    return int(r["demand"]), r.get("startTime")


def price_series(price):
    """{half-hour start: £/MWh} from the APX market index, skipping periods with no trading (price 0, volume 0)."""
    out = {}
    for p in (price or {}).get("data") or []:
        t = parse_iso(p.get("startTime"))
        if t is None or p.get("price") is None:
            continue
        if not p.get("volume") and not p.get("price"):
            continue
        out[t] = p["price"]
    return out


def latest_frequency(freq):
    rows = [r for r in freq or [] if r.get("frequency") is not None]
    if not rows:
        return None
    return max(rows, key=lambda r: r.get("measurementTime") or "")["frequency"]


def current_intensity(ci):
    try:
        i = ci["data"][0]["intensity"]
    except (KeyError, IndexError, TypeError):
        return None, None
    return (i.get("actual") if i.get("actual") is not None else i.get("forecast")), i.get("index")


def intensity_series(ci_range):
    out = {}
    for e in (ci_range or {}).get("data") or []:
        t = parse_iso(e.get("from"))
        i = e.get("intensity") or {}
        v = i.get("actual") if i.get("actual") is not None else i.get("forecast")
        if t is not None and v is not None:
            out[t] = v
    return out


def forecast_slots(fc, now):
    """48-hour forecast as [{from, to, intensity, index}], dropping half-hours already over."""
    slots = []
    for e in (fc or {}).get("data") or []:
        start, end = parse_iso(e.get("from")), parse_iso(e.get("to"))
        v = (e.get("intensity") or {}).get("forecast")
        if start is None or end is None or v is None or end <= now:
            continue
        slots.append({"from": iso(start), "to": iso(end), "intensity": v, "index": (e.get("intensity") or {}).get("index")})
    slots.sort(key=lambda s: s["from"])
    return slots


def best_window(slots, hours, now, horizon_hours=24):
    """The lowest-carbon run of `hours` consecutive half-hours starting within the next `horizon_hours`."""
    n = int(hours * 2)
    horizon = now + timedelta(hours=horizon_hours)
    best = None
    for i in range(len(slots) - n + 1):
        run = slots[i : i + n]
        if parse_iso(run[0]["from"]) >= horizon:
            break
        # Only consecutive half-hours count as one window.
        if any(parse_iso(run[j]["to"]) != parse_iso(run[j + 1]["from"]) for j in range(n - 1)):
            continue
        avg = sum(s["intensity"] for s in run) / n
        if best is None or avg < best["avg_intensity"]:
            best = {"hours": hours, "from": run[0]["from"], "to": run[-1]["to"], "avg_intensity": round(avg)}
    return best


def regional(reg):
    try:
        block = reg["data"][0]
    except (KeyError, IndexError, TypeError):
        return []
    out = []
    for r in block.get("regions") or []:
        intensity = r.get("intensity") or {}
        out.append(
            {
                "id": r.get("regionid"),
                "name": r.get("shortname"),
                "dno": r.get("dnoregion"),
                "kind": "nation" if r.get("regionid") in (15, 16, 17, 18) else "region",
                "intensity": intensity.get("forecast"),
                "index": intensity.get("index"),
                "mix": {m.get("fuel"): m.get("perc") for m in r.get("generationmix") or [] if m.get("fuel")},
                "from": block.get("from"),
                "to": block.get("to"),
            }
        )
    return out


# ---------------------------------------------------------------------------------------------------------
# Building the published data


def appliance_advice(intensity, price):
    if intensity is None and price is None:
        return "AMBER", "No live data at the moment, so no recommendation."
    low_carbon = intensity is not None and intensity < 100
    high_carbon = intensity is not None and intensity > 200
    cheap = price is not None and price < 50
    expensive = price is not None and price > 100
    if low_carbon or cheap:
        return "GREEN", "Great time to run high-energy appliances. The grid is " + (
            "running on clean energy." if low_carbon else "cheap right now."
        )
    if high_carbon or expensive:
        return "RED", "Put off high-energy appliances if you can. " + ("Carbon intensity is high." if high_carbon else "Prices are high.")
    return "AMBER", "Moderate conditions. Fine to run appliances, but there are better times."


def describe_window(w):
    if not w:
        return None
    start = parse_iso(w["from"]).astimezone(LONDON)
    end = parse_iso(w["to"]).astimezone(LONDON)
    return (
        f"The lowest-carbon {w['hours']:g}-hour window in the next 24 hours is forecast to be "
        f"{start:%H:%M} to {end:%H:%M} UK time ({start:%a %d %b}), averaging {w['avg_intensity']} gCO2/kWh."
    )


def update_records(records, gen, total, intensity, now, complete):
    records = {**DEFAULT_RECORDS, **(records or {})}
    # Only compare against records when every core feed answered: a partial mix would set false records.
    if not complete or total <= 0:
        return records
    label = now.strftime("%b %Y")
    wind_gw = gen["wind"] / 1000
    if wind_gw > records["highest_wind_gw"]["value"]:
        records["highest_wind_gw"] = {"value": round(wind_gw, 1), "date": label}
    zc = sum(gen[k] for k in ZERO_CARBON_KEYS) / total * 100
    if zc > records["highest_zero_carbon_pc"]["value"]:
        records["highest_zero_carbon_pc"] = {"value": round(zc, 1), "date": label}
    fossil = (gen["gas"] + gen["coal"]) / total * 100
    if fossil < records["lowest_fossil_fuel_pc"]["value"]:
        records["lowest_fossil_fuel_pc"] = {"value": round(fossil, 1), "date": label}
    if intensity is not None and 0 < intensity < records["lowest_carbon_intensity"]["value"]:
        records["lowest_carbon_intensity"] = {"value": intensity, "date": label}
    return records


def build(now, feeds, previous=None):
    """Turn decoded feeds into everything published for GB. `feeds` maps the keys of urls() to decoded
    responses (None where a fetch failed). Raises ValueError when there is no generation data at all,
    so the caller keeps the last good files rather than publishing zeros."""
    by_time = fuelinst_by_time(feeds.get("fuelinst"))
    if not by_time:
        raise ValueError("no FUELINST generation data")

    latest_t = max(by_time)
    gen = dict(by_time[latest_t])

    wind_series = embedded_wind_series(feeds.get("embedded"))
    solar_series = pvlive_series(feeds.get("pvlive"))
    embedded_wind = latest_value(wind_series, now)
    solar = latest_value(solar_series, now)
    gen["wind"] += embedded_wind
    gen["solar"] += solar

    def period_average(start):
        avg = average_mix(m for t, m in by_time.items() if t >= start)
        avg["wind"] += mean_over(wind_series, start, now)
        avg["solar"] += mean_over(solar_series, start, now)
        return avg

    total = sum(gen.values())
    national_demand, demand_time = latest_demand(feeds.get("indo"))
    # INDO is demand met from the transmission network; add what local wind and solar supplied to get
    # what Great Britain is actually using.
    demand = national_demand + embedded_wind + solar if national_demand is not None else None

    intensity, intensity_index = current_intensity(feeds.get("intensity"))
    prices = price_series(feeds.get("price"))
    price = prices[max(prices)] if prices else None
    frequency = latest_frequency(feeds.get("frequency"))

    scatter = []
    for t, v in sorted(intensity_series(feeds.get("intensity_week")).items()):
        if t in prices:
            scatter.append({"time": iso(t), "price": prices[t], "intensity": v})

    slots = forecast_slots(feeds.get("forecast"), now)
    windows = [w for w in (best_window(slots, h, now) for h in (1, 2, 4)) if w]
    regions = regional(feeds.get("regional"))

    # Last 24 hours, half-hourly: average the 5-minute readings in each half-hour and add solar and
    # embedded wind for the same half-hour.
    day_ago = now - timedelta(hours=24)
    buckets = {}
    for t, m in by_time.items():
        if t >= day_ago:
            buckets.setdefault(half_hour(t), []).append(m)
    timeline = []
    for t in sorted(buckets):
        row = average_mix(buckets[t])
        row["wind"] += wind_series.get(t, 0)
        row["solar"] += solar_series.get(t, 0)
        timeline.append({"time": iso(t), **row})

    complete = all(feeds.get(k) is not None for k in ("fuelinst", "pvlive", "embedded", "intensity"))
    prev = previous or {}
    records = update_records(prev.get("records"), gen, total, intensity, now, complete)

    zero_carbon = round(sum(gen[k] for k in ZERO_CARBON_KEYS) / total * 100, 1) if total else None
    status, advice = appliance_advice(intensity, price)
    ev_window = next((w for w in windows if w["hours"] == 4), None)

    data = {
        "updated": now.strftime("%Y-%m-%d %H:%M:%S UTC"),
        "generated_at": iso(now),
        "generation_time": iso(latest_t),
        "generation": gen,
        "past_day_average": period_average(now - timedelta(days=1)),
        "past_week_average": period_average(now - timedelta(days=7)),
        "past_month_average": period_average(now - timedelta(days=30)),
        "emissions": intensity,
        "emissions_index": intensity_index,
        "price": price,
        "scatter_data": scatter,
        "frequency": frequency,
        "metrics": {
            "total_generation_mw": total,
            "total_demand_mw": demand,
            "national_demand_mw": national_demand,
            "demand_time": demand_time,
            "embedded_wind_mw": embedded_wind,
            "solar_mw": solar,
            "zero_carbon_pc": zero_carbon,
        },
        "forecast": slots,
        "best_windows": windows,
        "regional": regions,
        "timeline_24h": timeline,
        "records": records,
        "sources": SOURCES,
    }

    stamp = data["updated"]
    api = {
        "summary-cards.json": {
            "timestamp": stamp,
            "zero_carbon_percentage": zero_carbon,
            "frequency_hz": round(frequency, 3) if frequency is not None else None,
            "demand_gw": round(demand / 1000, 2) if demand is not None else None,
            "generation_gw": round(total / 1000, 2),
            "emissions_g_kwh": intensity,
            "price_mwh": price,
        },
        "generation-by-type.json": {
            "timestamp": stamp,
            **{f"{name}_mw": sum(gen[k] for k in keys) for name, keys in GROUPS.items()},
        },
        "actionable-insights.json": {
            "timestamp": stamp,
            "appliance_usage": {"status": status, "recommendation": advice},
            "ev_charging": {
                "recommendation": describe_window(ev_window) or "No carbon forecast available right now.",
                "window": ev_window,
            },
            "best_windows": windows,
            "factors": {
                "emissions": intensity,
                "price": price,
                "is_low_carbon": intensity is not None and intensity < 100,
                "is_cheap": price is not None and price < 50,
            },
        },
        "generation-mix.json": {"timestamp": stamp, "generation_time": iso(latest_t), "unit": "MW", "mix": gen, "sources": SOURCES},
        "carbon-forecast.json": {
            "timestamp": stamp,
            "unit": "gCO2/kWh",
            "best_windows": windows,
            "forecast": slots,
            "sources": SOURCES[1:2],
        },
        "regional-intensity.json": {"timestamp": stamp, "unit": "gCO2/kWh", "regions": regions, "sources": SOURCES[1:2]},
        "generation-24h.json": {"timestamp": stamp, "unit": "MW", "interval": "30m", "series": timeline, "sources": SOURCES},
    }
    csvs = {
        "carbon-forecast.csv": (slots, ["from", "to", "intensity", "index"]),
        "regional-intensity.csv": (
            [
                {k: r[k] for k in ("id", "name", "kind", "intensity", "index", "from", "to")} | {f"{f}_pc": p for f, p in r["mix"].items()}
                for r in regions
            ],
            ["id", "name", "kind", "intensity", "index", "from", "to"]
            + [f"{f}_pc" for f in ("biomass", "coal", "imports", "gas", "nuclear", "other", "hydro", "solar", "wind")],
        ),
        "generation-24h.csv": (timeline, ["time"] + KEYS),
        "generation-mix.csv": ([{"source": k, "mw": v} for k, v in gen.items()], ["source", "mw"]),
    }
    return data, api, csvs
