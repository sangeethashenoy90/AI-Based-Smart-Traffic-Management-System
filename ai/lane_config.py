"""Per-camera lane polygon and count-line configuration.

Create data/lane_regions.json to calibrate normalized polygons for each
approach. Leaving a camera unconfigured is explicit in API state.
"""

import json
from pathlib import Path
from functools import lru_cache

CONFIG_PATH = Path(__file__).resolve().parents[1] / "data" / "lane_regions.json"


@lru_cache(maxsize=1)
def load_camera_config():
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def lane_regions_for(approach):
    from control.system_config import get_config
    override = get_config().get("cameras", {}).get(approach, {}).get("lanes")
    if override:
        return override
    return load_camera_config().get(approach, {}).get("lanes") or None


def count_line_for(approach):
    value = load_camera_config().get(approach, {}).get("count_line_y", 0.72)
    try:
        value = float(value)
    except (TypeError, ValueError):
        return 0.72
    return min(0.95, max(0.05, value))


def configured_count_line_for(approach):
    from control.system_config import get_config
    override = get_config().get("cameras", {}).get(approach, {}).get("count_line_y")
    return min(0.95, max(0.05, float(override))) if override is not None else count_line_for(approach)
