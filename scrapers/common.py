"""Shared pieces: half-hour flags -> hourly codes, CSV rows and writing.

Hourly codes:
    0 = power ON the whole hour
    1 = power OFF the whole hour
    2 = OFF in the first half of the hour (:00-:30), ON in the second
    3 = OFF in the second half of the hour (:30-:00), ON in the first
"""
from __future__ import annotations

import csv
import logging
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Iterable, Sequence

log = logging.getLogger(__name__)

HOURS = [f"{h:02d}" for h in range(24)]
HEADER = ["Date", "Region", "Group", *HOURS]


@dataclass(frozen=True)
class Row:
    day: date
    region: str
    group: str
    codes: tuple[int, ...]  # 24 values, 0..3

    def as_list(self) -> list[str]:
        return [self.day.isoformat(), self.region, self.group, *map(str, self.codes)]


def encode_hour(first_off: bool, second_off: bool) -> int:
    if first_off and second_off:
        return 1
    if first_off:
        return 2
    if second_off:
        return 3
    return 0


def halves_to_codes(halves: Sequence[bool]) -> tuple[int, ...]:
    """48 half-hour OFF flags -> 24 hourly codes."""
    if len(halves) != 48:
        raise ValueError(f"expected 48 half-hour flags, got {len(halves)}")
    return tuple(encode_hour(halves[2 * h], halves[2 * h + 1]) for h in range(24))


def minutes_to_halves(off_spans: Iterable[tuple[int, int]]) -> list[bool]:
    """Mark each half-hour OFF if any OFF span overlaps it.

    Spans are (start, end) in minutes from local midnight. Minutes past 1440
    (25-hour DST day) are clipped; a span not aligned to :00/:30 is logged.
    """
    halves = [False] * 48
    for start, end in off_spans:
        start, end = max(0, start), min(1440, end)
        if start % 30 or end % 30:
            log.warning("span %s-%s is not aligned to half-hours; any overlap counts as OFF", start, end)
        for i in range(48):
            lo, hi = i * 30, i * 30 + 30
            if start < hi and end > lo:
                halves[i] = True
    return halves


def validate(rows: Sequence[Row]) -> None:
    for r in rows:
        if len(r.codes) != 24 or any(c not in (0, 1, 2, 3) for c in r.codes):
            raise ValueError(f"bad codes for {r.region} {r.group} {r.day}: {r.codes}")


def group_key(group: str) -> tuple:
    return tuple(int(p) if p.isdigit() else p for p in group.split("."))


def write_csv(rows: Sequence[Row], path: Path, delimiter: str = ",") -> None:
    validate(rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    ordered = sorted(rows, key=lambda r: (r.day, r.region, group_key(r.group)))
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=delimiter)
        w.writerow(HEADER)
        w.writerows(r.as_list() for r in ordered)
