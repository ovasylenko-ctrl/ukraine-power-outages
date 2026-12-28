# Ukraine power outage schedules: harmonised hourly dataset

Hourly scheduled power outage data for 22 oblasts and
Kyiv city, harmonised into one tabular format, refreshed daily and archived as a time series.

| | |
| --- | --- |
| **Geographic coverage** | Ukraine, 22 admin-1 units (21 oblasts + Kyiv city), see [Coverage](#coverage) |
| **Unit of analysis** | Date x admin-1 unit x outage queue (черга / підчерга) |
| **Temporal resolution** | 24 hourly values per day, each encoding a half-hour split |
| **Update frequency** | Hourly (GitHub Actions); daily snapshot archived at 23:00 Kyiv time (EET/EEST) |
| **Historical archive** | Google Sheets, appended daily at 23:00 Kyiv time |
| **Formats** | JSON (per region and national), CSV |
| **Status** | Operational pilot; community-sourced, not an official operator release |

---

## Contents

1. [Purpose and intended use](#purpose-and-intended-use)
2. [Access: endpoints](#access-endpoints)
3. [Data dictionary](#data-dictionary)
4. [Coverage](#coverage)
5. [Methodology](#methodology)
6. [Data quality and limitations](#data-quality-and-limitations)
7. [Sources, licensing and attribution](#sources-licensing-and-attribution)
8. [Historical archive (Google Sheets)](#historical-archive-google-sheets)
9. [Operations](#operations)
10. [Development](#development)
11. [Disclaimer](#disclaimer)

---

## Purpose and intended use

Since 2022, attacks on Ukraine's energy infrastructure have led distribution system operators
to apply scheduled hourly outages. Each DSO publishes its schedules
in its own format: web pages, images, Telegram posts or APIs. That makes it hard to compare
regions or see trends over time.

This dataset puts all published schedules into **one consistent structure**. It supports:

- **Situational awareness**: which regions and queues face the most planned outage hours on a given day.
- **Trend analysis**: planned outage hours per region over weeks and months, from the archive.
- **Operational planning**: estimating power availability for facilities (health, WASH, shelters,
  collective sites) once the facility's queue is known.
- **Joint analysis**: linking to other admin-1 datasets through the oblast name or P-code
  (see [Coverage](#coverage)).

It describes **planned** outages. It does not record emergency outages or the power actually delivered. See [limitations](#data-quality-and-limitations).

---

## Access: endpoints

All files are on the `data` branch and are replaced at every refresh (no history on GitHub).

| Product | Endpoint | Content |
| --- | --- | --- |
| National daily (JSON) | `https://raw.githubusercontent.com/ovasylenko-ctrl/ukraine-power-outages/data/daily.json` | All regions, rows grouped by date, source status per region |
| Regional daily (JSON) | `https://raw.githubusercontent.com/ovasylenko-ctrl/ukraine-power-outages/data/regions/<Region>.json` | One region, e.g. `regions/Kyiv.json`, `regions/Lvivska.json` |
| National daily (CSV) | `https://raw.githubusercontent.com/ovasylenko-ctrl/ukraine-power-outages/data/latest.csv` | All regions, one row per date x region x queue |
| Rebuilt days (JSON) | `https://raw.githubusercontent.com/ovasylenko-ctrl/ukraine-power-outages/data/backfill/<YYYY-MM-DD>.json` | Past days rebuilt from upstream git history, same shape as `daily.json`, kept 14 days |
| Time series | Google Sheets (`History` sheet), access on request | All archived days |

`<Region>` takes the values in the `Region` column of the [Coverage](#coverage) table.
`raw.githubusercontent.com` caches responses for about 5 minutes.

---

## Data dictionary

### Tabular record (CSV row, and each element of `days[...]` in JSON)

| Column | Type | Description | Example |
| --- | --- | --- | --- |
| `Date` | string, `YYYY-MM-DD` | Schedule day in Kyiv local time | `2026-12-21` 
| `Region` | string | Admin-1 unit, Latin transliteration (see [Coverage](#coverage)) | `Kyivska` 
| `Group` | string | Outage queue / sub-queue as published by the DSO. Keep as text: `1.10` is not `1.1` | `3.2`
| `00` ... `23` | integer 0-3 | Hour of day, local time. `00` = 00:00-01:00, `23` = 23:00-24:00 | `1` 

### Hourly codes

| Code | Meaning | Planned outage minutes in the hour |
| --- | --- | --- |
| `0` | Power ON for the whole hour | 0 |
| `1` | Power OFF for the whole hour | 60 |
| `2` | OFF in the first half (:00-:30), ON in the second | 30 |
| `3` | OFF in the second half (:30-:00), ON in the first | 30 |

Planned outage hours for a row = count of `1` + 0.5 x count of `2` and `3`.

### JSON structure

`daily.json` (national):

```json
{
  "generatedAt": "2026-12-21T21:05:12+02:00",
  "timezone": "Europe/Kyiv",
  "codes": {"0": "on", "1": "off", "2": "off first half of hour", "3": "off second half of hour"},
  "columns": ["Date", "Region", "Group", "00", "01", "...", "23"],
  "days": {
    "2026-12-21": [["2026-12-21", "Kyiv", "1.1", 0, 0, 0, 0, 0, 0, 1, 1, "..."], "..."],
    "2026-12-22": ["..."]
  },
  "sources": [
    {"region": "Kyiv", "url": "https://raw.githubusercontent.com/...", "ok": true, "rows": 60,
     "last_updated": "2026-12-21T19:01:31Z", "stale": false, "error": null}
  ]
}
```

`regions/<Region>.json` has the same fields, plus `region`, with a single `source` object
in place of the `sources` list.

| Field | Meaning |
| --- | --- |
| `generatedAt` | Time this file was produced (ISO 8601, Kyiv offset) |
| `days` | Keys are schedule dates. Usually today; tomorrow appears once the DSO publishes it |
| `sources[].ok` | `false` = the upstream file could not be fetched; the region has no rows in this release |
| `sources[].last_updated` | When the upstream repository last refreshed its data (UTC) |
| `sources[].stale` | `true` if `last_updated` is more than 24 hours old or missing |
| `sources[].schedule_today` | `published` = the source has rows for today (Kyiv); `none` = the source was read but holds no schedule for today, i.e. the operator published none |

---

## Coverage

| Region (dataset value) | Admin-1 (EN) | Oblast (UA) | P-code* | DSO | Upstream repository |
| --- | --- | --- | --- | --- | --- |
| Cherkaska | Cherkasy | Черкаська | UA71 | Cherkasyoblenergo | OE_OUTAGE_DATA |
| Chernihivska | Chernihiv | Чернігівська | UA74 | Chernihivoblenergo | OE_OUTAGE_DATA |
| Chernivetska | Chernivtsi | Чернівецька | UA73 | Chernivtsioblenergo | eos_ua |
| Dnipropetrovska | Dnipropetrovsk | Дніпропетровська | UA12 | DTEK Dnipro Electric Networks | outage-data-ua |
| Ivano-Frankivska | Ivano-Frankivsk | Івано-Франківська | UA26 | Prykarpattiaoblenergo | OE_OUTAGE_DATA |
| Kharkivska | Kharkiv | Харківська | UA63 | Kharkivoblenergo | OE_OUTAGE_DATA |
| Khmelnytska | Khmelnytskyi | Хмельницька | UA68 | Khmelnytskoblenergo | OE_OUTAGE_DATA |
| Kirovohradska | Kirovohrad | Кіровоградська | UA35 | Kirovohradoblenergo | eos_ua |
| Kyiv | Kyiv city | м. Київ | UA80 | DTEK Kyiv Electric Networks | outage-data-ua |
| Kyivska | Kyiv | Київська | UA32 | DTEK Kyiv Regional Electric Networks | outage-data-ua |
| Lvivska | Lviv | Львівська | UA46 | Lvivoblenergo | outage-data-ua |
| Mykolaivska | Mykolaiv | Миколаївська | UA48 | Mykolaivoblenergo | eos_ua |
| Odeska | Odesa | Одеська | UA51 | DTEK Odesa Electric Networks | outage-data-ua |
| Poltavska | Poltava | Полтавська | UA53 | Poltavaoblenergo | OE_OUTAGE_DATA |
| Rivnenska | Rivne | Рівненська | UA56 | Rivneoblenergo | outage-data-ua |
| Sumska | Sumy | Сумська | UA59 | Sumyoblenergo | eos_ua |
| Ternopilska | Ternopil | Тернопільська | UA61 | Ternopiloblenergo | OE_OUTAGE_DATA |
| Vinnytska | Vinnytsia | Вінницька | UA05 | Vinnytsiaoblenergo | eos_ua |
| Volynska | Volyn | Волинська | UA07 | Volynoblenergo | eos_ua |
| Zakarpatska | Zakarpattia | Закарпатська | UA21 | Zakarpattiaoblenergo | outage-data-ua |
| Zaporizka | Zaporizhzhia | Запорізька | UA23 | Zaporizhzhiaoblenergo | OE_OUTAGE_DATA |
| Zhytomyrska | Zhytomyr | Житомирська | UA18 | Zhytomyroblenergo | OE_OUTAGE_DATA |

\* Admin-1 P-codes follow the Ukraine Common Operational Dataset for administrative
boundaries (COD-AB) published on HDX. Check them against the current COD-AB release before
joining. P-codes are not yet a column in the data files.

**Not covered:** Donetska (UA14), Luhanska (UA44), Khersonska (UA65), Autonomous Republic of
Crimea (UA01) and Sevastopol (UA85). These areas either publish no hourly schedules or are not
covered by the upstream repositories. A missing region means **no data**. It does not mean no
outages.

Queue systems differ by DSO. Most use 6 queues x 2 sub-queues (`1.1` to `6.2`). Kyiv city
uses `1.1` to `60.1`, and DTEK Dnipro uses `1.1` to `18.1` (`1.1` to `6.2` before
26.11.2026). Queue numbers are **not comparable across regions**. Compare regions on
aggregated measures such as planned outage hours, not on queue IDs.

---

## Methodology

```
DSO publications  ->  community collectors (GitHub)  ->  this pipeline  ->  JSON / CSV  ->  Google Sheets
(sites, images,       harmonise to a shared JSON      fetch, recode,     data branch     23:00 daily
 Telegram, APIs)      every few minutes to hourly     validate, publish  hourly     
```

1. **Acquisition.** Upstream community repositories scrape DSO publications and publish them
   in a shared JSON format (`fact.data[<Kyiv midnight epoch>]["GPV<queue>"]["1".."24"]`).
   This pipeline does not scrape DSO websites directly. It reads those repositories over
   `raw.githubusercontent.com`.
2. **Recoding.** Upstream values map to hourly codes as follows:

   | Upstream value | Upstream meaning | Code |
   | --- | --- | --- |
   | `yes` | Світло є (power on) | 0 |
   | `no` | Світла немає (power off) | 1 |
   | `first` | Off for the first 30 min | 2 |
   | `second` | Off for the second 30 min | 3 |
   | `maybe`, `mfirst`, `msecond` | Possible outage (whole hour / first / second half) | 1 / 2 / 3 (treated as off); 0 with `--possible-as-on` |

3. **Date handling.** Day keys are converted from Unix time to the calendar date in
   `Europe/Kyiv`. Hours are local clock hours, so a daylight-saving changeover day still has 24 columns.
4. **Validation.** Every row must have 24 known values. A queue with an unknown value is dropped
   and logged. A source that cannot be fetched is skipped and reported with `ok: false`, and the
   other regions are still published.
5. **Freshness check.** A source whose upstream `lastUpdated` is more than 24 hours old is flagged `stale`.
6. **Publication.** Every hour the per-region files, `daily.json` and `latest.csv` are
   force-pushed to the `data` branch as a single commit. GitHub can delay scheduled runs by
   several hours, so the most recent run before 23:00 is the one archived.
7. **Archiving.** At 23:00 Kyiv time a Google Apps Script appends that day's rows from
   `daily.json` to the archive. That snapshot is taken as the day's final schedule.
8. **Recovery.** Upstream repositories commit every update, so a missed day can be rebuilt
   from their git history as it stood at a chosen Kyiv time (default 21:30) with
   `scrapers/backfill.py`. Rebuilt days are published under `backfill/` and the Apps Script
   picks them up on its next run. `SnapshotAt` then shows the rebuild time.

---

## Data quality and limitations

Users should read these before analysing or presenting the data.

- **Planned, not actual.** The data shows announced schedules. Emergency outages (ГАВ),
  stabilisation outages, local network faults and schedules cancelled at short notice are not
  captured. Actual supply may be better or worse than shown.
- **Schedules change during the day.** DSOs often revise schedules after publication. The archive
  holds one snapshot per day (the last hourly run before 23:00 Kyiv). Earlier versions from the
  same day are not kept. `SnapshotAt` records which version was archived.
- **Secondary sources.** All data passes through independent community collectors. Parsing
  errors (for example, reading schedule images) can occur upstream. Spot checks against DSO
  publications are recommended. On 21.12.2026 the Volyn rows matched Volynoblenergo's own
  published image cell for cell.
- **Upstream refresh rates differ.** Some repositories refresh every few minutes, others once
  a night. Check `sources[].last_updated` and `stale` before using a region's data for a given day.
- **"Possible outage" values** (`maybe`, `mfirst`, `msecond`) are published by some DSOs
  (for example Poltava and Ternopil). They are coded as power OFF (conservative), so planned
  outage hours in those regions are an upper bound and the codes do not distinguish
  "possible" from "definite" outages.
- **Queue population unknown.** The dataset does not say how many households or facilities
  belong to each queue. Planned outage hours per queue are not a measure of people affected.
- **No data is not zero.** A region that is missing or `ok: false` on a day has unknown status.
  It must not be read as having no outages. A region with `schedule_today: none` was checked and
  the operator published no hourly schedule; it has no rows that day and is listed in the
  `No schedule published` column of the `Runs` sheet.
- **Source changes.** On 28.12.2026 Lvivska, Rivnenska and Zakarpatska moved from
  OE_OUTAGE_DATA to outage-data-ua: OE stopped updating those files after 23-25.12.2026,
  while outage-data-ua kept checking the operators and recorded no schedule.
- **Tomorrow's schedule** appears only after the DSO publishes it, usually in the evening, and
  is often revised.

---

## Sources, licensing and attribution

| Upstream repository | Maintainer | Regions | Licence / terms |
| --- | --- | --- | --- |
| [uapowerguardkit/outage-data-ua](https://github.com/uapowerguardkit/outage-data-ua) | Alexander Tartmin | Kyiv city, Kyivska, Dnipropetrovska, Odeska, Lvivska, Rivnenska, Zakarpatska | MIT for original materials; third-party data "as is", see its DISCLAIMER |
| [yaroslav2901/OE_OUTAGE_DATA](https://github.com/yaroslav2901/OE_OUTAGE_DATA) | Yaroslav Tsybulskyi | 9 regions (see Coverage) | Custom licence: **visible attribution required**, plus a link to the feedback chat https://t.me/OUTAGE_CHAT |
| [oldevnet/eos_ua](https://github.com/oldevnet/eos_ua) | oldevnet | Vinnytska, Volynska, Kirovohradska, Mykolaivska, Sumska, Chernivetska | **No licence file published**; reuse terms unclear, permission from the maintainer recommended |

Primary data belongs to the respective distribution system operators. None of the upstream
projects claims rights over it.

**Attribution when reusing or presenting this data:**

> Source: DSO hourly outage schedules (ГПВ), compiled by uapowerguardkit/outage-data-ua,
> yaroslav2901/OE_OUTAGE_DATA (feedback: https://t.me/OUTAGE_CHAT) and oldevnet/eos_ua;
> harmonised by ukraine-power-outages. Accessed <date>.

Code in this repository is MIT licensed (see [LICENSE](LICENSE)). That licence does not
cover the upstream data.

---

## Historical archive (Google Sheets)

`appsscript/Code.gs` is a Google Apps Script bound to the archive spreadsheet.

| Sheet | Content |
| --- | --- |
| `History` | One row per date x region x queue: `Date, Region, Group, 00..23, SnapshotAt` |
| `Runs` | One row per archive run: `RunAt, Date, Rows, SnapshotAt, Stale or failed sources, Status, No schedule published` |

- A trigger runs `archiveToday()` daily between 23:00 and 24:00 Kyiv time.
- It then catches up: any of the previous 14 days missing from `History` (back to the first
  archived day) is filled from `backfill/<date>.json` if one has been published.
- Re-running the same day replaces that day's rows, so the archive has no duplicates.
- `Date`, `Region` and `Group` are stored as plain text.
- Capacity: about 318 rows x 28 columns a day, or about 3.2 million cells a year. Google Sheets
  allows 10 million cells per file, so roll over to a new file about every 3 years (yearly
  files are simpler to manage).

**Setup:** open the spreadsheet, go to Extensions > Apps Script, paste `Code.gs`, enable "Show
appsscript.json" in Project Settings and paste `appsscript/appsscript.json`. Run
`installTrigger` once and approve the permissions. To backfill or repair a day while it is
still in `daily.json`, run `archiveDate('YYYY-MM-DD')`.

### Standalone alternative: outage-data-ua only

`appsscript/outage-data-ua/Code.gs` reads
[uapowerguardkit/outage-data-ua](https://github.com/uapowerguardkit/outage-data-ua) directly,
without this repository's workflow or `daily.json`. It covers the regions above except
Vinnytska, which that source does not publish. Column layout and hourly codes are the same as
`History`; rows go to the `OutageDataUA` sheet and runs to `OutageDataUA_Runs`.

- **Setup:** paste the file and its `appsscript.json` into Extensions > Apps Script, run
  `updateOutageDataUa` for today's data and `installOutageDataUaTrigger` for the daily run
  between 23:00 and 24:00 Kyiv time.
- Re-running replaces today's rows. A region whose file cannot be fetched keeps its earlier rows.
- It has no backfill: a day with no successful run is not recovered later.
- Values can differ from `History` where the main pipeline uses another upstream repository.

---

## Operations

| Component | Schedule (Kyiv time) | Where |
| --- | --- | --- |
| Collect and publish | Hourly at :17 UTC (GitHub may delay or skip runs on quiet repos) | `.github/workflows/update.yml` |
| Archive to Sheets | Daily 23:00-24:00 | Apps Script trigger |
| Manual refresh | Any time: Actions > Update outage schedules > Run workflow | GitHub |
| Recover missed days | Run workflow with `backfill_dates`, e.g. `2026-12-22 2026-12-23`; the Apps Script archives them on its next run | GitHub + Apps Script |

**Monitoring:** failed workflow runs show in the Actions tab and email the repository
owner. Archive runs and stale or failed sources are listed in the `Runs` sheet.

**Adding a region or source:** add an entry to `SOURCES` in `scrapers/github_sources.py`
(region name, repository, file path), add a fixture under `tests/fixtures/` and a test. The
upstream file must use the shared `fact.data` format. Other formats need their own parser.

---

## Development

```bash
pip install -r requirements.txt
python -m pytest                                     # unit tests on saved upstream fixtures
python -m scrapers.github_sources --out out          # writes out/regions/*.json, out/daily.json, out/latest.csv
```

Options: `--tab` (tab-separated CSV, default is comma), `--possible-as-on`, `--raw raw` (keep raw upstream
JSON), `--max-age 24` (staleness threshold in hours), `--fail-on-stale` (exit 1 if any
source is stale or failed).

| Path | Purpose |
| --- | --- |
| `scrapers/common.py` | Row model, hourly encoding, validation, CSV writer |
| `scrapers/github_sources.py` | Source list, parser, JSON builders, CLI |
| `scrapers/backfill.py` | Rebuilds a past day from upstream git history |
| `appsscript/` | Google Sheets archive script and manifest |
| `appsscript/outage-data-ua/` | Standalone Google Sheets parser for outage-data-ua only |
| `tests/` | Unit tests and upstream fixtures |
| `.github/workflows/update.yml` | Hourly collection, publication and on-demand backfill |

---

## Disclaimer

This is an independent, unofficial compilation. It is not affiliated with or endorsed by any
distribution system operator, Ukrenergo or the Government of Ukraine. Data is provided "as is",
without warranty of accuracy, completeness or timeliness. Do not use it as the only basis for
safety-critical or life-saving decisions. Always confirm current schedules with the relevant
operator.
