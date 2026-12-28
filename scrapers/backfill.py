"""Rebuild a past day's daily.json from the upstream repos' git history.

The upstream collectors commit every schedule update, so the version of each source file
as it stood at a given Kyiv time can be recovered from git. Used when the nightly run was
missed, e.g.:

    python -m scrapers.backfill --date 2026-12-22 --at 21:30 --out out/backfill

writes out/backfill/2026-12-22.json in the same shape as daily.json.
"""
from __future__ import annotations

import argparse
import json
import logging
import subprocess
import tempfile
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

from .github_sources import KYIV, SOURCES, SourceStatus, age_hours, build_daily, dump_json, parse

log = logging.getLogger(__name__)


def git(*args: str, cwd: Path) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def clone(repo: str, branch: str, since: datetime, dest: Path) -> Path:
    path = dest / repo.replace("/", "__")
    if not path.exists():
        subprocess.run(["git", "clone", "-q", "--filter=blob:none", "--no-checkout", "--branch", branch,
                        f"--shallow-since={since.astimezone(timezone.utc).isoformat()}",
                        f"https://github.com/{repo}.git", str(path)], check=True)
    return path


def backfill(day: date, at: time, workdir: Path, possible_as_off: bool = True) -> dict:
    cutoff = datetime.combine(day, at, KYIV)
    since = cutoff - timedelta(days=2)
    rows, statuses = [], []
    for src in SOURCES:
        url = f"https://github.com/{src.repo}/blob/{{sha}}/{src.path}"
        try:
            repo_dir = clone(src.repo, src.branch, since, workdir)
            sha = git("rev-list", "-1", f"--before={cutoff.isoformat()}", "HEAD", "--", src.path, cwd=repo_dir).strip()
            if not sha:
                raise RuntimeError(f"no commit of {src.path} before {cutoff.isoformat()}")
            payload = json.loads(git("show", f"{sha}:{src.path}", cwd=repo_dir))
        except Exception as e:
            log.error("%s: %s", src.region, e)
            statuses.append(SourceStatus(src.region, src.url, ok=False, error=str(e)))
            continue
        day_rows = [r for r in parse(payload, src.region, possible_as_off) if r.day == day]
        age = age_hours(payload, cutoff)
        statuses.append(SourceStatus(src.region, url.format(sha=sha), ok=True, rows=len(day_rows),
                                     last_updated=payload.get("lastUpdated"),
                                     stale=age is None or age > 24,
                                     error=None, schedule_today="published" if day_rows else "none"))
        log.info("%s: %d rows from %s", src.region, len(day_rows), sha[:10])
        rows.extend(day_rows)
    daily = build_daily(rows, statuses, now=cutoff)
    daily["backfill"] = {"asOf": cutoff.isoformat(timespec="seconds"),
                         "note": "rebuilt from upstream git history"}
    return daily


def main() -> None:
    ap = argparse.ArgumentParser(description="Rebuild a past day's daily.json from upstream git history")
    ap.add_argument("--date", required=True, type=date.fromisoformat, action="append",
                    help="YYYY-MM-DD; repeat for several days")
    ap.add_argument("--at", default="21:30", type=time.fromisoformat, help="Kyiv time of the snapshot (default 21:30)")
    ap.add_argument("--out", type=Path, default=Path("out/backfill"))
    ap.add_argument("--possible-as-on", action="store_true")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for day in args.date:
            daily = backfill(day, args.at, Path(tmp), not args.possible_as_on)
            n = len(daily["days"].get(day.isoformat(), []))
            dump_json(daily, args.out / f"{day.isoformat()}.json")
            log.info("%s: %d rows written", day, n)


if __name__ == "__main__":
    main()
