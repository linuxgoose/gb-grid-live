from datetime import datetime, timedelta, timezone

import pytest

from gridlive import gb


def test_build_from_real_feeds(now, gb_feeds):
    data, api, csvs = gb.build(now, gb_feeds)
    m = data["metrics"]
    assert m["total_generation_mw"] > 10_000
    # Demand is transmission demand plus what embedded wind and solar supplied locally.
    assert m["total_demand_mw"] == m["national_demand_mw"] + m["embedded_wind_mw"] + m["solar_mw"]
    assert m["embedded_wind_mw"] > 0
    assert 0 <= m["zero_carbon_pc"] <= 100
    assert data["emissions"] == 181
    assert 49 < data["frequency"] < 51
    assert len(data["regional"]) == 18
    assert data["timeline_24h"] and data["forecast"]
    assert set(api) >= {"summary-cards.json", "generation-by-type.json", "actionable-insights.json", "carbon-forecast.json"}
    assert set(csvs) >= {"carbon-forecast.csv", "regional-intensity.csv", "generation-24h.csv"}


def test_price_is_the_latest_not_the_oldest(now, gb_feeds):
    # The market index arrives newest first; an earlier version took the last item, a week-old price.
    data, *_ = gb.build(now, gb_feeds)
    newest = max(gb_feeds["price"]["data"], key=lambda p: p["startTime"])
    assert data["price"] == newest["price"]


def test_no_generation_refuses_to_publish(now, gb_feeds):
    gb_feeds["fuelinst"] = None
    with pytest.raises(ValueError):
        gb.build(now, gb_feeds)


def test_missing_secondary_feeds_publish_nulls(now, gb_feeds):
    for k in ("indo", "price", "frequency", "intensity", "forecast", "regional", "pvlive", "embedded"):
        gb_feeds[k] = None
    data, api, _ = gb.build(now, gb_feeds)
    assert data["price"] is None and data["emissions"] is None and data["frequency"] is None
    assert data["metrics"]["total_demand_mw"] is None
    assert api["actionable-insights.json"]["ev_charging"]["window"] is None


def test_records_not_updated_from_partial_data(now, gb_feeds):
    gb_feeds["pvlive"] = None
    previous = {"records": {**gb.DEFAULT_RECORDS, "highest_wind_gw": {"value": 0.1, "date": "x"}}}
    data, *_ = gb.build(now, gb_feeds, previous)
    assert data["records"]["highest_wind_gw"] == {"value": 0.1, "date": "x"}


def test_records_updated_from_complete_data(now, gb_feeds):
    previous = {"records": {**gb.DEFAULT_RECORDS, "highest_wind_gw": {"value": 0.1, "date": "x"}}}
    data, *_ = gb.build(now, gb_feeds, previous)
    assert data["records"]["highest_wind_gw"]["date"] == "Dec 2026"


def slots(start, values):
    out = []
    for i, v in enumerate(values):
        a = start + timedelta(minutes=30 * i)
        out.append({"from": gb.iso(a), "to": gb.iso(a + timedelta(minutes=30)), "intensity": v})
    return out


def test_best_window_finds_lowest_run():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    s = slots(start, [200, 200, 50, 60, 40, 200, 10, 300])
    w = gb.best_window(s, 1, start)
    # 60 then 40 (average 50) beats 50 then 60 (55).
    assert w["from"] == gb.iso(start + timedelta(hours=1, minutes=30)) and w["avg_intensity"] == 50


def test_best_window_skips_gaps():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    s = slots(start, [100, 10]) + slots(start + timedelta(hours=5), [10, 100])
    w = gb.best_window(s, 1, start)
    assert w["avg_intensity"] == 55  # the two 10s aren't adjacent in time


def test_best_window_respects_horizon():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    s = slots(start, [100] * 50 + [1, 1])  # the 1s start 25 hours out
    assert gb.best_window(s, 1, start, horizon_hours=24)["avg_intensity"] == 100


@pytest.mark.parametrize(
    "date,period,expected",
    [
        ("2026-01-15", 1, "2026-01-15T00:00:00Z"),
        ("2026-07-15", 1, "2026-07-14T23:00:00Z"),  # BST
        ("2026-03-29", 3, "2026-03-29T01:00:00Z"),  # spring forward: period 3 is 02:00 BST
        ("2026-10-25", 50, "2026-10-25T23:30:00Z"),  # autumn back: 50 periods
    ],
)
def test_settlement_period_to_utc(date, period, expected):
    assert gb.iso(gb.settlement_start(date, period)) == expected


def test_pvlive_stamps_are_period_end():
    s = gb.pvlive_series({"data": [[0, "2026-06-01T12:30:00Z", 9000.4]]})
    assert s == {datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc): 9000}


def test_advice():
    assert gb.appliance_advice(50, 120)[0] == "GREEN"
    assert gb.appliance_advice(250, 60)[0] == "RED"
    assert gb.appliance_advice(150, 70)[0] == "AMBER"
    assert gb.appliance_advice(None, None)[0] == "AMBER"
