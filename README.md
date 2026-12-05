# AW139 ADS-B archive extracts

Small, analysis-ready extracts of the [adsb.lol globe_history](https://github.com/adsblol/globe_history_2026) daily
archive, built on GitHub Actions so nothing large is downloaded anywhere else.

Each month is published as a release (`month-YYYY-MM`) with:

| File | Contents |
| --- | --- |
| `YYYY-MM-a139.tar` | every AW139 (ICAO type `A139`) trace worldwide, one gzip JSONL file per day |
| `YYYY-MM-heli-nswact.tar` | every helicopter (ADS-B category A7) or AW139 trace that enters New South Wales / ACT |
| `YYYY-MM-coverage.tar` | per-day all-traffic coverage grid over NSW/ACT (5 km cells, 4 altitude bands; see `scripts/extract.py`) |
| `YYYY-MM-stats.json` | counts and timings per day |

Trace lines are readsb `trace_full` JSON; the point format is documented in
[readsb's README-json](https://github.com/wiedehopf/readsb/blob/dev/README-json.md#trace-jsons).

## How it runs

`queue.txt` lists months to extract. Every 3 hours (and on any push to it) the `Extract month` workflow takes the first
month without a release, streams each day's ~3.3 GB archive (never stored), runs `scripts/extract.py` on up to 4 days at
a time and publishes the release. Missing days are listed in the release notes.

## Licence and credit

The data is from [adsb.lol](https://adsb.lol) and its feeders, made available under the
[Open Database License (ODbL) 1.0](https://opendatacommons.org/licenses/odbl/1.0/). These extracts are a derived
database and are released under the same licence. Please credit adsb.lol if you use them.
The scripts are released under the MIT licence.
