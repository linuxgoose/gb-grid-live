import json
import os
import sys
from datetime import datetime, timezone

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

FIXTURES = os.path.join(ROOT, "tests", "fixtures")

# The fixtures are real responses captured at this moment.
NOW = datetime(2026, 12, 8, 20, 45, tzinfo=timezone.utc)


def fixture_text(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as f:
        return f.read()


def fixture_json(name):
    return json.loads(fixture_text(name))


@pytest.fixture
def now():
    return NOW


@pytest.fixture
def gb_feeds():
    keys = ["fuelinst", "indo", "price", "frequency", "intensity", "intensity_week", "forecast", "regional", "pvlive", "embedded"]
    return {k: fixture_json(f"{k}.json") for k in keys}


@pytest.fixture
def canada_raw():
    return {
        "ieso_gen": fixture_text("ieso_gen.xml"),
        "ieso_demand": fixture_text("ieso_demand.xml"),
        "hq_gen": fixture_json("hq_gen.json"),
        "hq_demand": fixture_json("hq_demand.json"),
        "aeso": fixture_text("aeso.html"),
    }
