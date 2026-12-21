from datetime import date

import pytest

from scrapers.common import Row, encode_hour, halves_to_codes, minutes_to_halves, validate, write_csv


def test_encode_hour():
    assert encode_hour(False, False) == 0
    assert encode_hour(True, True) == 1
    assert encode_hour(True, False) == 2
    assert encode_hour(False, True) == 3


def test_halves_to_codes():
    halves = [False] * 48
    halves[0] = halves[1] = True
    halves[2] = True
    halves[5] = True
    assert halves_to_codes(halves)[:4] == (1, 2, 3, 0)


def test_minutes_to_halves_clips_25h_day():
    assert minutes_to_halves([(1410, 1500)])[47] is True


def test_validate_rejects_bad_code():
    with pytest.raises(ValueError):
        validate([Row(date(2026, 12, 21), "X", "1.1", (5,) * 24)])


def test_write_csv_sorts_groups_numerically(tmp_path):
    rows = [Row(date(2026, 12, 21), "Kyiv", g, (0,) * 24) for g in ("10.1", "2.1", "1.1")]
    out = tmp_path / "k.csv"
    write_csv(rows, out)
    lines = out.read_text().splitlines()
    assert lines[0] == "Date,Region,Group," + ",".join(f"{h:02d}" for h in range(24))
    assert [l.split(",")[2] for l in lines[1:]] == ["1.1", "2.1", "10.1"]
