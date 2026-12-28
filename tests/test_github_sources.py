import json
from datetime import date
from pathlib import Path

from scrapers.github_sources import SOURCES, parse

FIX = Path(__file__).parent / "fixtures"
TS = "1797804000"  # 2026-12-21 00:00 Kyiv
DAY = date(2026, 12, 21)


def load(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


def by_group(rows):
    return {r.group: r.codes for r in rows}


def payload(values):
    return {"fact": {"data": {TS: {"GPV1.1": {str(h + 1): v for h, v in enumerate(values)}}}}}


def test_dtek_kyiv_fixture():
    rows = parse(load("dtek_kyiv.json"), "Kyiv")
    assert {r.day for r in rows} == {DAY}
    g = by_group(rows)
    assert g["1.1"] == (0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 0, 0, 0, 3, 1, 1, 1, 1, 1, 1, 0, 0, 0)
    assert g["2.1"][6] == 3 and g["2.1"][11] == 2 and g["2.1"][21] == 2


def test_eos_volyn_fixture_matches_operator_image():
    # Volynoblenergo PNG for 21.12.2026 09:50: 2.1 off 14:00-15:00,
    # 3.2 off 14:00-18:30, 5.1 off 18:30-20:00
    g = by_group(parse(load("eos_volyn.json"), "Volynska"))
    assert g["2.1"][13:16] == (0, 1, 0)
    assert g["3.2"][14:20] == (1, 1, 1, 1, 2, 0)
    assert g["5.1"][17:21] == (0, 3, 1, 0)


def test_oe_poltava_possible_outages():
    data = load("oe_poltava.json")
    off = by_group(parse(data, "Poltavska"))["1.1"]  # default: possible = off
    on = by_group(parse(data, "Poltavska", possible_as_off=False))["1.1"]
    assert (on[11], on[18], on[23]) == (0, 0, 0)
    assert (off[11], off[18], off[23]) == (2, 3, 3)
    assert on[9:11] == off[9:11] == (3, 1)


def test_unknown_value_skips_group():
    assert parse(payload(["weird"] + ["yes"] * 23), "X") == []


def test_sources_unique_and_raw_github():
    regions = [s.region for s in SOURCES]
    assert len(regions) == len(set(regions)) == 22
    assert all(s.url.startswith("https://raw.githubusercontent.com/") for s in SOURCES)


def test_age_hours():
    from datetime import datetime, timezone

    from scrapers.github_sources import age_hours

    now = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
    assert age_hours({"lastUpdated": "2026-12-21T09:00:00.000Z"}, now) == 3
    assert age_hours({"lastUpdated": "2026-12-21T09:00:00"}, now) == 3
    assert age_hours({}, now) is None
    assert age_hours({"lastUpdated": "garbage"}, now) is None


def test_build_daily_groups_rows_by_date():
    from datetime import datetime

    from scrapers.github_sources import KYIV, SourceStatus, build_daily

    rows = parse(load("dtek_kyiv.json"), "Kyiv") + parse(load("eos_volyn.json"), "Volynska")
    status = [SourceStatus("Kyiv", "u", ok=True, rows=2), SourceStatus("Volynska", "u", ok=False, error="x")]
    daily = build_daily(rows, status, now=datetime(2026, 12, 21, 23, 0, tzinfo=KYIV))
    assert daily["generatedAt"] == "2026-12-21T23:00:00+02:00"
    assert daily["columns"][:4] == ["Date", "Region", "Group", "00"]
    day = daily["days"]["2026-12-21"]
    assert [r[1] for r in day] == ["Kyiv", "Kyiv", "Volynska", "Volynska", "Volynska"]
    assert day[0][:3] == ["2026-12-21", "Kyiv", "1.1"] and len(day[0]) == 27
    assert daily["sources"][1]["ok"] is False


def test_write_outputs_per_region_files(tmp_path):
    from scrapers.github_sources import SourceStatus, write_outputs

    rows = parse(load("dtek_kyiv.json"), "Kyiv") + parse(load("eos_volyn.json"), "Volynska")
    statuses = [SourceStatus("Kyiv", "u", ok=True, rows=2), SourceStatus("Volynska", "u", ok=True, rows=3),
                SourceStatus("Lvivska", "u", ok=False, error="timeout")]
    write_outputs(rows, statuses, tmp_path)
    assert sorted(p.name for p in (tmp_path / "regions").iterdir()) == ["Kyiv.json", "Volynska.json"]
    kyiv = json.loads((tmp_path / "regions" / "Kyiv.json").read_text(encoding="utf-8"))
    assert kyiv["region"] == "Kyiv" and len(kyiv["days"]["2026-12-21"]) == 2 and kyiv["source"]["ok"] is True
    daily = json.loads((tmp_path / "daily.json").read_text(encoding="utf-8"))
    assert len(daily["days"]["2026-12-21"]) == 5 and len(daily["sources"]) == 3
    assert (tmp_path / "latest.csv").exists()


def test_lviv_rivne_zakarpattia_from_dtek_repo():
    by_region = {s.region: s for s in SOURCES}
    for region, path in [("Lvivska", "data/lviv.json"), ("Rivnenska", "data/rivne.json"),
                         ("Zakarpatska", "data/zakarpattia.json")]:
        assert by_region[region].repo == "uapowerguardkit/outage-data-ua"
        assert by_region[region].path == path
