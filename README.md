# Ukraine power outages

Hourly power outage schedules (графіки погодинних відключень) for Ukrainian regions,
collected into one CSV format and kept as history.

## CSV format

    Date,Region,Group,00,01,...,23
    2026-12-21,Kyiv,1.1,0,0,0,0,0,0,1,1,1,1,1,0,0,0,3,1,1,1,1,1,1,0,0,0

| Code | Meaning |
| --- | --- |
| 0 | Power on the whole hour |
| 1 | Power off the whole hour |
| 2 | Off in the first half of the hour (:00-:30) |
| 3 | Off in the second half of the hour (:30-:00) |

- `Date`: schedule day in Kyiv time, `YYYY-MM-DD`
- `Region`: Latin oblast name (`Kyiv` for the city, `Kyivska`, `Lvivska`, ...)
- `Group`: queue / subqueue as published (`1.1` ... `6.2`; Kyiv city up to `60.1`)

## Sources

Schedules are read from community repos that publish the same JSON format
(see `scrapers/github_sources.py` for the full list of 22 regions):

| Repo | Regions |
| --- | --- |
| [uapowerguardkit/outage-data-ua](https://github.com/uapowerguardkit/outage-data-ua) | Kyiv city, Kyivska, Dnipropetrovska, Odeska |
| [oldevnet/eos_ua](https://github.com/oldevnet/eos_ua) | Vinnytska, Volynska, Kirovohradska, Mykolaivska, Sumska, Chernivetska |
| [yaroslav2901/OE_OUTAGE_DATA](https://github.com/yaroslav2901/OE_OUTAGE_DATA) | Cherkaska, Chernihivska, Kharkivska, Khmelnytska, Lvivska, Poltavska, Ivano-Frankivska, Rivnenska, Ternopilska, Zakarpatska, Zaporizka, Zhytomyrska |

Value mapping: `yes` 0, `no` 1, `first` 2, `second` 3. Possible outages
(`maybe`, `mfirst`, `msecond`) are written as 0 unless `--possible-as-off` is set.

## Outputs

GitHub keeps only the current snapshot, no history. Once a day, between 21:00 and 22:00
Kyiv time, the workflow (`.github/workflows/update.yml`) collects all regions and
force-pushes a single commit to the `data` branch with:

| File | URL | Content |
| --- | --- | --- |
| `regions/<Region>.json` | `https://raw.githubusercontent.com/ovasylenko-ctrl/ukraine-power-outages/data/regions/Kyiv.json` | One region: `region`, `generatedAt`, `columns`, `days`, `source` status |
| `daily.json` | `https://raw.githubusercontent.com/ovasylenko-ctrl/ukraine-power-outages/data/daily.json` | All regions: `generatedAt`, `columns`, `days`, `sources` status list |
| `latest.csv` | `https://raw.githubusercontent.com/ovasylenko-ctrl/ukraine-power-outages/data/latest.csv` | All regions as CSV |

`days` maps `YYYY-MM-DD` to rows shaped like the CSV:
`["2026-12-21", "Kyiv", "1.1", 0, 0, ...]`. Region names are the `Region` values listed in
`scrapers/github_sources.py`. A region whose source failed has no file that day and is
reported with `ok: false` in `daily.json`. Run the workflow by hand (Actions > Run workflow)
to refresh at any other time.

## History in Google Sheets

`appsscript/Code.gs` runs once a day between 23:00 and 24:00 Kyiv time, reads `daily.json`
and appends that day's rows to the `History` sheet (re-runs replace the day). Each run is
logged in the `Runs` sheet with any stale or failed sources.

Setup: open the spreadsheet, Extensions > Apps Script, paste `Code.gs` and `appsscript.json`
(enable "Show appsscript.json" in Project Settings), run `installTrigger` once and approve.

## Run locally

    python -m scrapers.github_sources --out out [--tab] [--possible-as-off] [--raw raw] \
        [--max-age 24] [--fail-on-stale]

A source whose `lastUpdated` is older than `--max-age` hours is logged as stale;
`--fail-on-stale` makes the run exit with code 1.

## Development

    pip install -r requirements.txt
    python -m pytest
