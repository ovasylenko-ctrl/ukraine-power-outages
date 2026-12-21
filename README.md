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

## Development

    pip install -r requirements.txt
    python -m pytest
