"""Collect outage schedules from community GitHub repos and write the project CSV.

All sources below publish the same JSON shape (originally DTEK's site format):

    {"regionId": "kyiv", "lastUpdated": "2026-12-21T11:01:31Z",
     "fact": {"update": "21.12.2026 13:01", "today": 1797804000,
              "data": {"1797804000": {"GPV1.1": {"1": "yes", ..., "24": "no"}, ...}}},
     "preset": {...}}

- "data" keys are unix timestamps of Kyiv midnight for each day (today, sometimes tomorrow).
- Hour "1" = 00:00-01:00 ... "24" = 23:00-24:00.
- Values (from preset.time_type): yes = power on, no = off, first = off first 30 min,
  second = off second 30 min, maybe / mfirst / msecond = POSSIBLE outage (whole / first / second half).
  Possible outages are coded as off (1 / 2 / 3) by default.

Hourly codes written to CSV: 0 on, 1 off, 2 off first half, 3 off second half.
"""
from __future__ import annotations

import argparse
import json
import logging
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from .common import HEADER, Row, group_key, validate, write_csv

log = logging.getLogger(__name__)
KYIV = ZoneInfo("Europe/Kyiv")
RAW = "https://raw.githubusercontent.com/{repo}/{branch}/{path}"


@dataclass(frozen=True)
class Source:
    region: str  # value written to the CSV Region column
    repo: str
    path: str
    branch: str = "main"

    @property
    def url(self) -> str:
        return RAW.format(repo=self.repo, branch=self.branch, path=self.path)


EOS = "oldevnet/eos_ua"
OE = "yaroslav2901/OE_OUTAGE_DATA"
DTEK = "uapowerguardkit/outage-data-ua"

# One source per region. Poltava is in both OE and DTEK repos; OE is used.
SOURCES: list[Source] = [
    Source("Kyiv", DTEK, "data/kyiv.json"),
    Source("Kyivska", DTEK, "data/kyiv-region.json"),
    Source("Dnipropetrovska", DTEK, "data/dnipro.json"),
    Source("Odeska", DTEK, "data/odesa.json"),
    # Moved from OE on 28.12.2026: OE stopped updating these files after 23-25.12.2026.
    Source("Lvivska", DTEK, "data/lviv.json"),
    Source("Rivnenska", DTEK, "data/rivne.json"),
    Source("Zakarpatska", DTEK, "data/zakarpattia.json"),
    Source("Vinnytska", EOS, "data/Vinnytsiaoblenerho.json"),
    Source("Volynska", EOS, "data/Volynoblenerho.json"),
    Source("Kirovohradska", EOS, "data/Kirovohradoblenerho.json"),
    Source("Mykolaivska", EOS, "data/Mykolaivoblenerho.json"),
    Source("Sumska", EOS, "data/Sumyoblenerho.json"),
    Source("Chernivetska", EOS, "data/Chernivtsioblenerho.json"),
    Source("Cherkaska", OE, "data/Cherkasyoblenergo.json"),
    Source("Chernihivska", OE, "data/Chernihivoblenergo.json"),
    Source("Kharkivska", OE, "data/Kharkivoblenerho.json"),
    Source("Khmelnytska", OE, "data/Khmelnytskoblenerho.json"),
    Source("Poltavska", OE, "data/Poltavaoblenergo.json"),
    Source("Ivano-Frankivska", OE, "data/Prykarpattiaoblenerho.json"),
    Source("Ternopilska", OE, "data/Ternopiloblenerho.json"),
    Source("Zaporizka", OE, "data/Zaporizhzhiaoblenergo.json"),
    Source("Zhytomyrska", OE, "data/Zhytomyroblenergo.json"),
]

DEFINITE = {"yes": 0, "no": 1, "first": 2, "second": 3}
POSSIBLE_AS_OFF = {"maybe": 1, "mfirst": 2, "msecond": 3}
POSSIBLE_AS_ON = {"maybe": 0, "mfirst": 0, "msecond": 0}


def value_map(possible_as_off: bool) -> dict[str, int]:
    return {**DEFINITE, **(POSSIBLE_AS_OFF if possible_as_off else POSSIBLE_AS_ON)}


def parse(payload: dict[str, Any], region: str, possible_as_off: bool = True) -> list[Row]:
    vmap = value_map(possible_as_off)
    rows: list[Row] = []
    for ts, groups in payload.get("fact", {}).get("data", {}).items():
        day = datetime.fromtimestamp(int(ts), KYIV).date()
        for gkey, hours in groups.items():
            group = gkey.removeprefix("GPV")
            try:
                codes = tuple(vmap[hours[str(h)]] for h in range(1, 25))
            except KeyError as e:
                log.warning("%s %s %s: unknown or missing value %s, group skipped", region, group, day, e)
                continue
            rows.append(Row(day, region, group, codes))
    return rows


def age_hours(payload: dict[str, Any], now: datetime | None = None) -> float | None:
    """Hours since the source's lastUpdated (ISO, UTC), or None if missing or unreadable."""
    raw = payload.get("lastUpdated")
    if not raw:
        return None
    try:
        updated = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None
    if updated.tzinfo is None:
        updated = updated.replace(tzinfo=timezone.utc)
    now = now or datetime.now(timezone.utc)
    return (now - updated).total_seconds() / 3600


def fetch(src: Source, client: httpx.Client) -> dict[str, Any]:
    resp = client.get(src.url)
    resp.raise_for_status()
    return resp.json()


@dataclass
class SourceStatus:
    region: str
    url: str
    ok: bool
    rows: int = 0
    last_updated: str | None = None
    stale: bool = False
    error: str | None = None
    # "published" if the source has rows for today (Kyiv), "none" if the source was read
    # but holds no schedule for today (operator published none), None if not checked.
    schedule_today: str | None = None


def collect(raw_dir: Path | None = None, possible_as_off: bool = True,
            sources: list[Source] = SOURCES, max_age_hours: float = 24.0) -> tuple[list[Row], list[SourceStatus]]:
    """Fetch and parse every source. A failing source is recorded and skipped."""
    stamp = datetime.now(KYIV).strftime("%Y%m%dT%H%M%S")
    all_rows: list[Row] = []
    statuses: list[SourceStatus] = []
    with httpx.Client(timeout=30, follow_redirects=True) as client:
        for src in sources:
            try:
                payload = fetch(src, client)
            except Exception as e:  # one source failing must not stop the others
                log.error("%s: fetch failed (%s): %s", src.region, src.url, e)
                statuses.append(SourceStatus(src.region, src.url, ok=False, error=str(e)))
                continue
            if raw_dir:
                raw_dir.mkdir(parents=True, exist_ok=True)
                (raw_dir / f"{src.region}_{stamp}.json").write_text(json.dumps(payload, ensure_ascii=False))
            rows = parse(payload, src.region, possible_as_off)
            age = age_hours(payload)
            stale = age is None or age > max_age_hours
            log.info("%s: %d rows, source updated %s", src.region, len(rows), payload.get("lastUpdated"))
            if stale:
                log.warning("%s: source is stale (lastUpdated %s)", src.region, payload.get("lastUpdated"))
            today = datetime.now(KYIV).date()
            schedule = "published" if any(r.day == today for r in rows) else "none"
            if schedule == "none":
                log.info("%s: no schedule for %s in source", src.region, today)
            statuses.append(SourceStatus(src.region, src.url, ok=True, rows=len(rows),
                                         last_updated=payload.get("lastUpdated"), stale=stale,
                                         schedule_today=schedule))
            all_rows.extend(rows)
    return all_rows, statuses


def _days(rows: list[Row]) -> dict[str, list[list[Any]]]:
    validate(rows)
    days: dict[str, list[list[Any]]] = {}
    for r in sorted(rows, key=lambda r: (r.day, r.region, group_key(r.group))):
        days.setdefault(r.day.isoformat(), []).append([r.day.isoformat(), r.region, r.group, *r.codes])
    return days


def _envelope(now: datetime) -> dict[str, Any]:
    return {
        "generatedAt": now.isoformat(timespec="seconds"),
        "timezone": "Europe/Kyiv",
        "codes": {"0": "on", "1": "off", "2": "off first half of hour", "3": "off second half of hour"},
        "columns": HEADER,
    }


def build_region(region: str, rows: list[Row], status: SourceStatus, now: datetime | None = None) -> dict[str, Any]:
    """One region's schedule: regions/<Region>.json."""
    now = now or datetime.now(KYIV)
    return {"region": region, **_envelope(now), "days": _days(rows), "source": asdict(status)}


def build_daily(rows: list[Row], statuses: list[SourceStatus], now: datetime | None = None) -> dict[str, Any]:
    """The inter-regional summary: every region's rows grouped by date, plus source status."""
    now = now or datetime.now(KYIV)
    return {**_envelope(now), "days": _days(rows), "sources": [asdict(s) for s in statuses]}


def write_outputs(rows: list[Row], statuses: list[SourceStatus], out_dir: Path, delimiter: str = ",") -> None:
    """Overwrite out/regions/<Region>.json, out/daily.json and out/latest.csv. No history is kept."""
    now = datetime.now(KYIV)
    regions_dir = out_dir / "regions"
    regions_dir.mkdir(parents=True, exist_ok=True)
    for status in statuses:
        if not status.ok:
            continue  # keep no file rather than an empty one; daily.json still reports the failure
        region_rows = [r for r in rows if r.region == status.region]
        dump_json(build_region(status.region, region_rows, status, now), regions_dir / f"{status.region}.json")
    dump_json(build_daily(rows, statuses, now), out_dir / "daily.json")
    write_csv(rows, out_dir / "latest.csv", delimiter)


def dump_json(obj: Any, path: Path) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description="Community GitHub outage data -> regions/*.json, daily.json, latest.csv")
    ap.add_argument("--out", type=Path, default=Path("out"))
    ap.add_argument("--raw", type=Path, default=None, help="folder to keep raw JSON snapshots")
    ap.add_argument("--tab", action="store_true", help="tab-separated CSV instead of comma")
    ap.add_argument("--possible-as-on", action="store_true",
                    help="code possible outages (maybe/mfirst/msecond) as on (default: off, i.e. 1/2/3)")
    ap.add_argument("--max-age", type=float, default=24.0,
                    help="hours after which a source's lastUpdated counts as stale (default 24)")
    ap.add_argument("--fail-on-stale", action="store_true", help="exit with code 1 if any source is stale")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    rows, statuses = collect(args.raw, not args.possible_as_on, max_age_hours=args.max_age)
    if not rows:
        log.error("no rows collected; outputs left unchanged")
        raise SystemExit(1)
    write_outputs(rows, statuses, args.out, "\t" if args.tab else ",")
    log.info("total %d rows", len(rows))
    stale = [s.region for s in statuses if s.stale or not s.ok]
    if stale:
        log.warning("stale or failed sources: %s", ", ".join(stale))
        if args.fail_on_stale:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
