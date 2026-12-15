"""Download the Copernicus Marine files the engine reads, under the exact names it expects.

Only missing files are downloaded. Credentials: `copernicusmarine login`, or COPERNICUSMARINE_SERVICE_USERNAME and
COPERNICUSMARINE_SERVICE_PASSWORD in the environment or in .env (never committed). Dataset ids, versions, periods
and file names come from config/data_sources.toml.
Run from the repository root:  uv run --group data python -m pipeline.download_copernicus [--dry-run]
"""
import argparse
import os

from pipeline.data_config import ROOT, bounding_box, load_config

REQUEST_KEYS = ('static', 'temp_evt', 'sal_evt', 'temp_mon', 'sal_mon')


def load_dotenv() -> None:
    """Load KEY=VALUE lines of .env into os.environ without overriding variables already set."""
    path = ROOT / '.env'
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith('#') and '=' in line:
            k, v = line.split('=', 1)
            if v.strip():
                os.environ.setdefault(k.strip(), v.strip().strip('"\''))


def build_requests(cfg: dict) -> list[dict]:
    """One keyword dict for copernicusmarine.subset per expected file."""
    c, box = cfg['copernicus'], bounding_box(cfg)
    out = []
    for key in REQUEST_KEYS:
        d = c[key]
        req = dict(dataset_id=d['dataset_id'], dataset_version=d['dataset_version'], variables=d['variables'],
                   **box, coordinates_selection_method=c['coordinates_selection_method'],
                   output_filename=d['file'], output_directory=str(ROOT / c['output_dir']))
        if 'start' in d:
            req.update(start_datetime=d['start'], end_datetime=d['end'])
        out.append(req)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--dry-run', action='store_true', help='list the requests (and let Copernicus validate them) without downloading')
    args = ap.parse_args()
    load_dotenv()
    cfg = load_config()
    requests = build_requests(cfg)
    have_creds = bool(os.environ.get('COPERNICUSMARINE_SERVICE_USERNAME') and os.environ.get('COPERNICUSMARINE_SERVICE_PASSWORD'))
    print(f'credentials in environment: {"yes" if have_creds else "no (falling back to copernicusmarine login)"}')
    import copernicusmarine
    for req in requests:
        target = ROOT / cfg['copernicus']['output_dir'] / req['output_filename']
        status = 'present' if target.exists() else 'missing'
        print(f'[{status}] {target.relative_to(ROOT)}')
        print('    ' + ', '.join(f'{k}={v}' for k, v in req.items() if k not in ('output_filename', 'output_directory')))
        if status == 'present':
            continue
        if args.dry_run:
            try:
                copernicusmarine.subset(**req, dry_run=True, disable_progress_bar=True)
            except Exception as exc:  # report, keep listing the remaining requests
                print(f'    dry-run request failed: {type(exc).__name__}: {exc}')
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        copernicusmarine.subset(**req, disable_progress_bar=True)
        print(f'    downloaded {target.name}')


if __name__ == '__main__':
    main()
