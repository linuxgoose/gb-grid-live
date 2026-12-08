"""Canada: live electricity from the provinces whose system operators publish open, keyless data.

- Ontario: IESO public reports (generator output by fuel, hourly; real-time demand, 5-minute).
- Québec: Hydro-Québec open data (production by source, hourly; demand, 15-minute). CC BY-NC 4.0.
- Alberta: AESO Current Supply Demand report (generation by fuel group and interchange, about every 2 minutes).

The other provinces and territories don't publish a live generation mix as open data, so they're listed
without figures. Carbon intensity is estimated from each mix with lifecycle emission factors.
"""

import re
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from xml.etree import ElementTree  # nosec B405
from zoneinfo import ZoneInfo

from .common import EMISSION_FACTORS, intensity_from_mix, iso, parse_iso, zero_carbon_pc

IESO_GEN = "https://reports-public.ieso.ca/public/GenOutputCapability/PUB_GenOutputCapability.xml"
IESO_DEMAND = "https://reports-public.ieso.ca/public/RealtimeTotals/PUB_RealtimeTotals.xml"
HQ = "https://donnees.hydroquebec.com/api/explore/v2.1/catalog/datasets"
HQ_GEN = f"{HQ}/production-electricite-quebec/records?limit=48&order_by=date%20desc&where=valeurs_total%3E0"
HQ_DEMAND = f"{HQ}/demande-electricite-quebec/records?limit=1&order_by=date%20desc&where=valeurs_demandetotal%20is%20not%20null"
AESO_CSD = "http://ets.aeso.ca/ets_web/ip/Market/Reports/CSDReportServlet"

# IESO reports use Eastern Standard Time all year round.
IESO_TZ = timezone(timedelta(hours=-5))
EDMONTON = ZoneInfo("America/Edmonton")
HISTORY_DAYS = 7

PROVINCES = {
    "ON": {
        "name": "Ontario",
        "operator": "IESO",
        "interval": "hourly",
        "source": "https://www.ieso.ca/en/Power-Data",
        "terms": "https://www.ieso.ca/en/Terms-of-Use",
    },
    "QC": {
        "name": "Québec",
        "operator": "Hydro-Québec",
        "interval": "hourly",
        "source": "https://donnees.hydroquebec.com/",
        "licence": "CC BY-NC 4.0",
    },
    "AB": {
        "name": "Alberta",
        "operator": "AESO",
        "interval": "about every 2 minutes",
        "source": "http://ets.aeso.ca/",
        "terms": "https://www.aeso.ca/legal/",
    },
}
NOT_PUBLISHED = [
    "British Columbia",
    "Saskatchewan",
    "Manitoba",
    "New Brunswick",
    "Nova Scotia",
    "Prince Edward Island",
    "Newfoundland and Labrador",
    "Yukon",
    "Northwest Territories",
    "Nunavut",
]


def _xml_root(text):
    # These are plain data reports: refuse DTDs and entities outright rather than trust the parser with them.
    if "<!DOCTYPE" in text or "<!ENTITY" in text:
        raise ValueError("unexpected DTD in XML report")
    root = ElementTree.fromstring(  # nosec B314
        text.encode("utf-8") if isinstance(text, str) else text
    )
    for el in root.iter():
        if "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]
    return root


def _num(s):
    try:
        return float(str(s).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------------------------------------
# Ontario

ON_FUELS = {
    "NUCLEAR": "nuclear",
    "GAS": "gas",
    "HYDRO": "hydro",
    "WIND": "wind",
    "SOLAR": "solar",
    "BIOFUEL": "biomass",
    "OTHER": "other",
    "STORAGE": "storage",
}


def parse_ieso_generation(text):
    """Hourly {fuel: MW} for today from GenOutputCapability. Returns [(hour_end_utc, mix)] oldest first."""
    root = _xml_root(text)
    day = root.findtext(".//Date")
    if not day:
        return []
    base = datetime.strptime(day.strip(), "%Y-%m-%d").replace(tzinfo=IESO_TZ)
    hours = {}
    for g in root.iter("Generator"):
        fuel = ON_FUELS.get((g.findtext("FuelType") or "").strip().upper(), "other")
        for o in g.iter("Output"):
            h, mw = _num(o.findtext("Hour")), _num(o.findtext("EnergyMW"))
            if h is None or mw is None:
                continue
            mix = hours.setdefault(int(h), {})
            mix[fuel] = mix.get(fuel, 0) + mw
    return [((base + timedelta(hours=h)).astimezone(timezone.utc), {k: round(v) for k, v in hours[h].items()}) for h in sorted(hours)]


def parse_ieso_demand(text):
    """Latest (time_utc, Ontario demand MW) from RealtimeTotals."""
    root = _xml_root(text)
    day, hour = root.findtext(".//DeliveryDate"), _num(root.findtext(".//DeliveryHour"))
    if not day or hour is None:
        return None, None
    latest = None
    for ie in root.iter("IntervalEnergy"):
        interval = _num(ie.findtext("Interval"))
        for mq in ie.iter("MQ"):
            if (mq.findtext("MarketQuantity") or "").strip().upper() == "ONTARIO DEMAND":
                mw = _num(mq.findtext("EnergyMW"))
                if interval is not None and mw is not None and (latest is None or interval > latest[0]):
                    latest = (interval, mw)
    if latest is None:
        return None, None
    start = datetime.strptime(day.strip(), "%Y-%m-%d").replace(tzinfo=IESO_TZ)
    t = start + timedelta(hours=int(hour) - 1, minutes=5 * int(latest[0]))
    return t.astimezone(timezone.utc), round(latest[1])


# ---------------------------------------------------------------------------------------------------------
# Québec

QC_FUELS = {
    "valeurs_hydraulique": "hydro",
    "valeurs_eolien": "wind",
    "valeurs_solaire": "solar",
    "valeurs_thermique": "oil",
    "valeurs_autres": "other",
}


def parse_hq_generation(data):
    """[(time_utc, mix)] oldest first from Hydro-Québec production records."""
    out = []
    for r in (data or {}).get("results") or []:
        t = parse_iso(r.get("date"))
        if t is None or not r.get("valeurs_total"):
            continue
        mix = {fuel: round(r[k]) for k, fuel in QC_FUELS.items() if isinstance(r.get(k), (int, float))}
        out.append((t, mix))
    out.sort(key=lambda x: x[0])
    return out


def parse_hq_demand(data):
    for r in (data or {}).get("results") or []:
        t, mw = parse_iso(r.get("date")), r.get("valeurs_demandetotal")
        if t is not None and isinstance(mw, (int, float)):
            return t, round(mw)
    return None, None


# ---------------------------------------------------------------------------------------------------------
# Alberta

AB_FUELS = {
    "COGENERATION": "gas",
    "COMBINED CYCLE": "gas",
    "GAS FIRED STEAM": "gas",
    "SIMPLE CYCLE": "gas",
    "GAS": "gas",
    "COAL": "coal",
    "DUAL FUEL": "gas",
    "WIND": "wind",
    "SOLAR": "solar",
    "HYDRO": "hydro",
    "ENERGY STORAGE": "storage",
    "STORAGE": "storage",
    "OTHER": "other",
}


class _Rows(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self._row, self._cell = [], None, None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._row is not None and self._cell is not None:
            self._row.append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            if any(self._row):
                self.rows.append(self._row)
            self._row = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def parse_aeso(text):
    """Alberta snapshot from the Current Supply Demand report: time, mix by fuel, demand, interchange."""
    m = re.search(r"Last Update\s*:\s*([A-Z][a-z]{2} \d{1,2}, \d{4} \d{1,2}:\d{2})", text)
    if not m:
        return None
    t = datetime.strptime(m.group(1), "%b %d, %Y %H:%M").replace(tzinfo=EDMONTON).astimezone(timezone.utc)
    p = _Rows()
    p.feed(text)
    summary, mix, interchange = {}, {}, {}
    section = None
    for row in p.rows:
        first = row[0].upper()
        if first in ("SUMMARY", "GENERATION", "INTERCHANGE"):
            section = first
            continue
        if section == "GENERATION" and first == "GROUP":
            continue
        if section == "INTERCHANGE" and first == "PATH":
            continue
        if first == "TOTAL" and section in ("GENERATION", "INTERCHANGE"):
            section = None  # end of the summary tables; the per-asset tables follow
            continue
        if section == "SUMMARY" and len(row) >= 2:
            summary[row[0]] = _num(row[1])
        elif section == "GENERATION" and len(row) >= 3 and first in AB_FUELS:
            fuel = AB_FUELS[first]
            tng = _num(row[2]) or 0
            mix[fuel] = mix.get(fuel, 0) + round(tng)
        elif section == "INTERCHANGE" and len(row) >= 2:
            interchange[row[0]] = _num(row[1])
    if not mix:
        return None
    demand = summary.get("Alberta Internal Load (AIL)")
    return {
        "time": t,
        "mix": mix,
        "demand_mw": round(demand) if demand is not None else None,
        "interchange_mw": round(summary["Net Actual Interchange"]) if summary.get("Net Actual Interchange") is not None else None,
        "interchange": {k: round(v) for k, v in interchange.items() if v is not None},
    }


# ---------------------------------------------------------------------------------------------------------
# Building the published data


def _point(t, mix):
    return {
        "time": iso(t),
        "generation_mw": sum(v for v in mix.values() if v > 0),
        "intensity": intensity_from_mix(mix),
        "zero_carbon_pc": zero_carbon_pc(mix),
        "mix": mix,
    }


def _merge_history(old, new, now):
    cutoff = now - timedelta(days=HISTORY_DAYS)
    merged = {p["time"]: p for p in old or [] if isinstance(p, dict) and p.get("time")}
    for p in new:
        merged[p["time"]] = p
    return [merged[k] for k in sorted(merged) if (parse_iso(k) or now) >= cutoff]


def build(now, raw, previous=None):
    """`raw` holds the fetched text/JSON per source key (None where a fetch failed). Provinces whose
    feed failed keep their last snapshot, marked stale, so the page never blanks."""
    prev = previous or {}
    prev_provinces = {p["code"]: p for p in prev.get("provinces") or [] if isinstance(p, dict)}
    prev_history = prev.get("history") or {}
    errors = []

    snapshots = {}

    def attempt(code, fn):
        try:
            snap = fn()
            if snap:
                snapshots[code] = snap
            else:
                errors.append(f"{code}: no data in report")
        except Exception as e:  # noqa: BLE001 - a malformed report must not take down the other provinces
            errors.append(f"{code}: {e}")

    def ontario():
        if raw.get("ieso_gen") is None:
            return None
        hours = parse_ieso_generation(raw["ieso_gen"])
        if not hours:
            return None
        t, mix = hours[-1]
        dt, demand = parse_ieso_demand(raw["ieso_demand"]) if raw.get("ieso_demand") else (None, None)
        return {"time": t, "mix": mix, "demand_mw": demand, "demand_time": dt, "series": hours}

    def quebec():
        if raw.get("hq_gen") is None:
            return None
        rows = parse_hq_generation(raw["hq_gen"])
        if not rows:
            return None
        t, mix = rows[-1]
        dt, demand = parse_hq_demand(raw.get("hq_demand"))
        return {"time": t, "mix": mix, "demand_mw": demand, "demand_time": dt, "series": rows}

    def alberta():
        if raw.get("aeso") is None:
            return None
        snap = parse_aeso(raw["aeso"])
        if snap:
            snap["series"] = [(snap["time"], snap["mix"])]
        return snap

    attempt("ON", ontario)
    attempt("QC", quebec)
    attempt("AB", alberta)

    provinces, history = [], {}
    for code, meta in PROVINCES.items():
        snap = snapshots.get(code)
        if snap is None:
            old = prev_provinces.get(code)
            if old:
                provinces.append({**old, "stale": True})
            history[code] = _merge_history(prev_history.get(code), [], now)
            continue
        mix = {k: v for k, v in snap["mix"].items()}
        demand_time = snap.get("demand_time")
        provinces.append(
            {
                "code": code,
                **meta,
                "as_of": iso(snap["time"]),
                "stale": False,
                "generation_mw": sum(v for v in mix.values() if v > 0),
                "demand_mw": snap.get("demand_mw"),
                "demand_as_of": iso(demand_time) if demand_time else None,
                "interchange_mw": snap.get("interchange_mw"),
                "interchange": snap.get("interchange"),
                "intensity": intensity_from_mix(mix),
                "intensity_estimated": True,
                "zero_carbon_pc": zero_carbon_pc(mix),
                "mix": mix,
            }
        )
        history[code] = _merge_history(prev_history.get(code), [_point(t, m) for t, m in snap["series"]], now)

    live = [p for p in provinces if p.get("generation_mw")]
    combined_mix = {}
    for p in live:
        for f, v in p["mix"].items():
            combined_mix[f] = combined_mix.get(f, 0) + v
    totals = {
        "provinces": [p["code"] for p in live],
        "generation_mw": sum(p["generation_mw"] for p in live),
        "demand_mw": sum(p["demand_mw"] for p in live if p.get("demand_mw") is not None) or None,
        "intensity": intensity_from_mix(combined_mix),
        "zero_carbon_pc": zero_carbon_pc(combined_mix),
        "mix": combined_mix,
    }

    data = {
        "updated": now.strftime("%Y-%m-%d %H:%M:%S UTC"),
        "generated_at": iso(now),
        "provinces": provinces,
        "totals": totals,
        "history": history,
        "not_published": NOT_PUBLISHED,
        "emission_factors": {"unit": "gCO2e/kWh", "basis": "IPCC AR5 WG3 Annex III lifecycle medians", "values": EMISSION_FACTORS},
        "errors": errors,
    }
    csv_rows = [
        {
            "code": p["code"],
            "name": p["name"],
            "as_of": p.get("as_of"),
            "stale": p.get("stale"),
            "generation_mw": p.get("generation_mw"),
            "demand_mw": p.get("demand_mw"),
            "intensity_estimate": p.get("intensity"),
            "zero_carbon_pc": p.get("zero_carbon_pc"),
            **{f"{f}_mw": v for f, v in (p.get("mix") or {}).items()},
        }
        for p in provinces
    ]
    fields = ["code", "name", "as_of", "stale", "generation_mw", "demand_mw", "intensity_estimate", "zero_carbon_pc"] + [
        f"{f}_mw" for f in EMISSION_FACTORS
    ]
    return data, {"canada.csv": (csv_rows, fields)}
