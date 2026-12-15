"""Download the hourly ERA5 10 m wind series from Open-Meteo and write it in the shape load_wind expects.

Output: data/raw/openmeteo/era5_hourly_central_gulf.json with top-level keys meta, time, wind_speed_10m and
wind_direction_10m. Open-Meteo terms allow non-commercial use only (see docs/data-pipeline.md).
Run from the repository root:  uv run --group data python -m pipeline.download_era5 [--dry-run] [--force]
"""
from datetime import datetime, timezone
from urllib.parse import urlencode
import argparse
import json

import httpx

from pipeline.data_config import ROOT, load_config


def request_params(cfg: dict, start: str, end: str) -> dict:
    """Query parameters for one archive request."""
    e = cfg['era5']
    return dict(latitude=e['latitude'], longitude=e['longitude'], start_date=start, end_date=end,
                hourly=','.join(e['hourly']), models=e['model'], wind_speed_unit=e['wind_speed_unit'],
                timezone=e['timezone'])


def chunks(cfg: dict) -> list[tuple[str, str]]:
    """Request windows: one per calendar year of the climatology, then the event period."""
    e = cfg['era5']
    out = [(f'{y}-01-01', f'{y}-12-31') for y in range(int(e['climatology_start'][:4]), int(e['climatology_end'][:4]) + 1)]
    out.append((e['event_start'], e['event_end']))
    return out


def fetch(url: str, params: dict) -> dict:
    """GET one window, with a few retries for transient errors and rate limits."""
    import time
    for attempt in range(5):
        r = httpx.get(url, params=params, timeout=120)
        if r.status_code == 200:
            return r.json()
        if r.status_code in (429, 502, 503, 504) and attempt < 4:
            time.sleep(30 * (attempt + 1))
            continue
        raise RuntimeError(f'Open-Meteo {r.status_code}: {r.text[:300]}')


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--dry-run', action='store_true', help='print the requests without downloading')
    ap.add_argument('--force', action='store_true', help='overwrite an existing output file')
    args = ap.parse_args()
    cfg = load_config()
    e = cfg['era5']
    out = ROOT / e['output']
    windows = chunks(cfg)
    if args.dry_run:
        print(f'output: {out.relative_to(ROOT)} ({"exists" if out.exists() else "missing"})')
        print(f'point: {e["longitude"]} E, {e["latitude"]} N ({e["point_status"]})')
        for start, end in windows:
            print(f'GET {e["url"]}?{urlencode(request_params(cfg, start, end))}')
        return
    if out.exists() and not args.force:
        print(f'{out.relative_to(ROOT)} already present; use --force to download again')
        return
    time_, speed, direction, cell, units = [], [], [], None, None
    for start, end in windows:
        print(f'{start} .. {end}', flush=True)
        d = fetch(e['url'], request_params(cfg, start, end))
        h = d['hourly']
        time_ += h['time']; speed += h['wind_speed_10m']; direction += h['wind_direction_10m']
        this = (d['latitude'], d['longitude'])
        if cell not in (None, this):
            raise RuntimeError(f'grid cell changed between windows: {cell} vs {this}')
        cell, units = this, d['hourly_units']
    meta = dict(source='Open-Meteo Historical Weather API (ERA5)', url=e['url'], model=e['model'],
                requested_latitude=e['latitude'], requested_longitude=e['longitude'], point_status=e['point_status'],
                returned_latitude=cell[0], returned_longitude=cell[1], hourly_units=units,
                wind_speed_unit=e['wind_speed_unit'], timezone=e['timezone'],
                periods=[list(w) for w in windows], license='Open-Meteo: non-commercial use only',
                downloaded_at=datetime.now(timezone.utc).isoformat(timespec='seconds'))
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix('.json.tmp')
    tmp.write_text(json.dumps(dict(meta=meta, time=time_, wind_speed_10m=speed, wind_direction_10m=direction)))
    tmp.replace(out)
    print(f'wrote {out.relative_to(ROOT)}: {len(time_)} hours, ERA5 cell {cell[1]} E, {cell[0]} N')


if __name__ == '__main__':
    main()
