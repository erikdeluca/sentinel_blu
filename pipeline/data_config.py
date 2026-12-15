"""Shared loader for config/data_sources.toml (single source of truth for the raw-data pipeline)."""
from pathlib import Path
import json
import tomllib

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / 'config/data_sources.toml'


def load_config() -> dict:
    """Parse config/data_sources.toml."""
    with CONFIG_PATH.open('rb') as stream:
        return tomllib.load(stream)


def bounding_box(cfg: dict) -> dict:
    """Frame extent from config/spatial_frame.json (every domain polygon) plus the configured margin."""
    frame = json.loads((ROOT / cfg['bbox']['frame_file']).read_text())
    domain = frame['domain']
    points = list(domain['include_polygon'])
    for polygon in domain.get('exclude_polygons', {}).values():
        points += polygon
    lons, lats = [p[0] for p in points], [p[1] for p in points]
    m = cfg['bbox']['margin_deg']
    return dict(minimum_longitude=round(min(lons) - m, 4), maximum_longitude=round(max(lons) + m, 4),
                minimum_latitude=round(min(lats) - m, 4), maximum_latitude=round(max(lats) + m, 4))
