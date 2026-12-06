# AW139 ADS-B archive extracts

Small, analysis-ready extracts of the [adsb.lol globe_history](https://github.com/adsblol/globe_history_2026) daily
archive, built on GitHub Actions so nothing large is downloaded anywhere else.

Each month is published as a release (`month-YYYY-MM`), and each week as `week-YYYY-MM-DD` (that day and the 6 after it), with:

| File | Contents |
| --- | --- |
| `YYYY-MM-a139.tar` | every AW139 (ICAO type `A139`) trace worldwide, one gzip JSONL file per day |
| `YYYY-MM-heli-nswact.tar` | every helicopter (ADS-B category A7) or AW139 trace that enters New South Wales / ACT |
| `YYYY-MM-coverage.tar` | per-day all-traffic coverage grid over NSW/ACT (5 km cells, 4 bands of height above the ground; see `scripts/extract.py`) |
| `YYYY-MM-stats.json` | counts and timings per day |

Trace lines are readsb `trace_full` JSON; the point format is documented in
[readsb's README-json](https://github.com/wiedehopf/readsb/blob/dev/README-json.md#trace-jsons).

## How it runs

`queue.txt` lists months to extract. Every 3 hours (and on any push to it) the `Extract month` workflow takes the first
month without a release, streams each day's ~3.3 GB archive (never stored), runs `scripts/extract.py` on up to 4 days at
a time and publishes the release. Missing days are listed in the release notes.

## Ground heights

`scripts/nswact-ground.bin.gz` is a 0.01° (about 1 km) grid of ground height in feet over NSW/ACT, sampled from
[AWS Terrain Tiles](https://registry.opendata.aws/terrain-tiles/) (terrarium, zoom 10), which are built from SRTM,
GMTED, ETOPO1 and other public sources ([attribution](https://github.com/tilezen/joerd/blob/master/docs/attribution.md)).
Heights above ground use each aircraft's GPS height where it sends one, otherwise its pressure altitude.

## Licence and credit

The data is from [adsb.lol](https://adsb.lol) and its feeders, made available under the
[Open Database License (ODbL) 1.0](https://opendatacommons.org/licenses/odbl/1.0/). These extracts are a derived
database and are released under the same licence. Please credit adsb.lol if you use them.
The scripts are released under the MIT licence.
