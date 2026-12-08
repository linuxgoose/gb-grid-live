from datetime import timedelta

import pytest

from gridlive import canada, common


def test_build_from_real_feeds(now, canada_raw):
    data, csvs = canada.build(now, canada_raw)
    by_code = {p["code"]: p for p in data["provinces"]}
    assert set(by_code) == {"ON", "QC", "AB"}
    assert data["errors"] == []
    for p in by_code.values():
        assert p["generation_mw"] > 1000
        assert p["intensity"] is not None and p["intensity_estimated"]
        assert not p["stale"]
    assert by_code["QC"]["mix"]["hydro"] > by_code["QC"]["mix"]["wind"]
    assert by_code["AB"]["mix"]["gas"] > 0 and by_code["AB"]["interchange_mw"] is not None
    assert by_code["ON"]["demand_mw"] > 10_000
    assert data["totals"]["generation_mw"] == sum(p["generation_mw"] for p in by_code.values())
    assert "canada.csv" in csvs


def test_ieso_hours_are_eastern_standard_time(canada_raw):
    hours = canada.parse_ieso_generation(canada_raw["ieso_gen"])
    t, _ = hours[0]
    # Hour 1 of 2026-12-08 ends at 01:00 EST = 06:00 UTC.
    assert common.iso(t) == "2026-12-08T06:00:00Z"


def test_aeso_time_is_mountain_time(canada_raw):
    snap = canada.parse_aeso(canada_raw["aeso"])
    assert snap["time"].utcoffset() == timedelta(0)
    assert snap["mix"]["wind"] > 0


def test_failed_province_keeps_last_snapshot_marked_stale(now, canada_raw):
    first, _ = canada.build(now, canada_raw)
    canada_raw["aeso"] = None
    second, _ = canada.build(now + timedelta(minutes=15), canada_raw, first)
    ab = next(p for p in second["provinces"] if p["code"] == "AB")
    assert ab["stale"] is True
    assert second["history"]["AB"]  # history isn't dropped either


def test_history_accumulates_and_expires(now, canada_raw):
    first, _ = canada.build(now, canada_raw)
    later = now + timedelta(days=canada.HISTORY_DAYS + 1)
    canada_raw["aeso"] = None
    second, _ = canada.build(later, canada_raw, first)
    assert second["history"]["AB"] == []


def test_garbage_report_is_reported_not_raised(now, canada_raw):
    canada_raw["ieso_gen"] = "<html>maintenance</html>"
    canada_raw["aeso"] = "<html>nothing here</html>"
    data, _ = canada.build(now, canada_raw)
    assert len(data["errors"]) == 2
    assert [p["code"] for p in data["provinces"]] == ["QC"]


def test_xml_with_entities_is_refused():
    evil = '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><Document><Date>&a;</Date></Document>'
    with pytest.raises(ValueError):
        canada.parse_ieso_generation(evil)


def test_intensity_estimate():
    assert common.intensity_from_mix({"hydro": 100}) == 24
    assert common.intensity_from_mix({"gas": 50, "wind": 50}) == round((490 * 50 + 11 * 50) / 100)
    assert common.intensity_from_mix({}) is None
    assert common.zero_carbon_pc({"gas": 1, "nuclear": 3}) == 75.0
