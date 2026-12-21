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

## Run

    python -m scrapers.github_sources --out data [--tab] [--possible-as-off] [--raw raw] \
        [--max-age 24] [--fail-on-stale]

Writes `data/<date>/<Region>.csv`, `data/<date>/all.csv` and `data/latest.csv`.

## Development

    pip install -r requirements.txt
    python -m pytest

A source whose `lastUpdated` is older than `--max-age` hours is logged as stale;
`--fail-on-stale` makes the run exit with code 1.

The workflow in `.github/workflows/update.yml` runs every 15 minutes and commits `data/`
only when a file changed, so git history keeps every schedule version.
