"""Shared helpers: fetching open data safely, time handling and writing files atomically."""

import csv
import io
import json
import os
import tempfile
import urllib.request
from datetime import datetime, timezone

USER_AGENT = os.environ.get("GRIDLIVE_USER_AGENT", "gb-grid-live (open-data dashboard)")

# Upstream feeds are public, but we still treat them as untrusted: cap how much we read so a broken or
# hostile server can't exhaust memory on the box that runs the cron job.
MAX_RESPONSE_BYTES = 32 * 1024 * 1024
TIMEOUT_SECONDS = 20

# Lifecycle emission factors in gCO2e/kWh: IPCC AR5 WG3 Annex III medians. Used only where an operator
# doesn't publish carbon intensity itself (Canada), so the figures there are labelled as estimates.
EMISSION_FACTORS = {
    "coal": 820,
    "oil": 650,
    "gas": 490,
    "biomass": 230,
    "other": 300,
    "solar": 48,
    "hydro": 24,
    "nuclear": 12,
    "wind": 11,
    "storage": 0,
}
ZERO_CARBON = ("nuclear", "hydro", "wind", "solar")


class FetchError(Exception):
    pass


def fetch_bytes(url):
    if not url.startswith("https://") and not url.startswith("http://ets.aeso.ca/"):
        # AESO's public report server only answers over plain HTTP; everything else must be HTTPS.
        raise FetchError(f"refusing non-HTTPS URL: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:  # nosec B310
            body = resp.read(MAX_RESPONSE_BYTES + 1)
    except Exception as e:  # noqa: BLE001 - any network failure is reported the same way
        raise FetchError(f"{url}: {e}") from e
    if len(body) > MAX_RESPONSE_BYTES:
        raise FetchError(f"{url}: response larger than {MAX_RESPONSE_BYTES} bytes")
    return body


def fetch_text(url):
    return fetch_bytes(url).decode("utf-8", errors="replace")


def fetch_json(url):
    try:
        return json.loads(fetch_bytes(url))
    except json.JSONDecodeError as e:
        raise FetchError(f"{url}: not JSON ({e})") from e


def try_fetch(fn, url, errors):
    """Fetch, recording the failure instead of raising, so one broken feed doesn't blank the whole page."""
    try:
        return fn(url)
    except FetchError as e:
        errors.append(str(e))
        print(f"warning: {e}")
        return None


def iso(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(s):
    """Parse the ISO 8601 shapes the feeds use ('2026-12-08T20:30Z', '...:00Z', '...+00:00')."""
    if not s:
        return None
    s = s.strip().replace("Z", "+00:00")
    if len(s) == 16 + 6 and s[16] == "+":  # 2026-12-08T20:30+00:00 (no seconds)
        s = s[:16] + ":00" + s[16:]
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def intensity_from_mix(mix):
    """Generation-weighted carbon intensity (gCO2e/kWh) for a {fuel: MW} mix, or None with no generation."""
    total = sum(v for v in mix.values() if v > 0)
    if total <= 0:
        return None
    grams = sum(EMISSION_FACTORS.get(f, EMISSION_FACTORS["other"]) * v for f, v in mix.items() if v > 0)
    return round(grams / total)


def zero_carbon_pc(mix):
    total = sum(v for v in mix.values() if v > 0)
    if total <= 0:
        return None
    return round(sum(mix.get(f, 0) for f in ZERO_CARBON if mix.get(f, 0) > 0) / total * 100, 1)


def write_atomic(path, text):
    """Write via a temporary file and rename, so the web server never serves a half-written file."""
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".tmp-", suffix=os.path.basename(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def write_json(path, data):
    write_atomic(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def write_csv(path, rows, fields):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in fields})
    write_atomic(path, buf.getvalue())


def read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return None
