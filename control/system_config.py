"""Validated, database-backed runtime settings for the traffic prototype."""

from copy import deepcopy
import math

from db import db_operations

APPROACHES = ("North", "South", "East", "West")
DEFAULT_CONFIG = {
    "density_thresholds": {"low_max": 3, "medium_max": 7},
    "signal": {
        "min_green_seconds": 10,
        "max_green_seconds": 45,
        "yellow_seconds": 3,
        "all_red_seconds": 1,
        "green_seconds": {"Low": 15, "Medium": 25, "High": 40},
        "queue_bonus_seconds_per_vehicle": 1,
        "max_wait_seconds": 120,
    },
    "prediction": {"history_days": 84, "min_sample_days": 2, "horizon_hours": 3},
    "cameras": {},
}

_config = deepcopy(DEFAULT_CONFIG)
_loaded = False


def validate_config(candidate):
    """Return (normalized config, errors); reject partial or unsafe values."""
    if not isinstance(candidate, dict):
        return None, ["Configuration must be a JSON object."]
    config = deepcopy(DEFAULT_CONFIG)
    errors = []
    try:
        thresholds = candidate["density_thresholds"]
        low = int(thresholds["low_max"])
        medium = int(thresholds["medium_max"])
        if low < 0 or medium <= low or medium > 1000:
            errors.append("Density thresholds must satisfy 0 <= low_max < medium_max <= 1000.")
        config["density_thresholds"] = {"low_max": low, "medium_max": medium}

        signal = candidate["signal"]
        minimum, maximum = int(signal["min_green_seconds"]), int(signal["max_green_seconds"])
        yellow_seconds = int(signal.get("yellow_seconds", 3))
        all_red_seconds = int(signal.get("all_red_seconds", 1))
        green = {level: int(signal["green_seconds"][level]) for level in ("Low", "Medium", "High")}
        queue_bonus = float(signal["queue_bonus_seconds_per_vehicle"])
        max_wait = int(signal["max_wait_seconds"])
        if minimum < 3 or maximum < minimum or maximum > 180:
            errors.append("Green limits must satisfy 3 <= min <= max <= 180 seconds.")
        if any(value < minimum or value > maximum for value in green.values()):
            errors.append("Each density green duration must be within the configured limits.")
        if not math.isfinite(queue_bonus) or not 0 <= queue_bonus <= 10 or not 10 <= max_wait <= 3600:
            errors.append("Queue bonus or maximum wait is outside the allowed range.")
        if not 1 <= yellow_seconds <= 10 or not 0 <= all_red_seconds <= 5:
            errors.append("Yellow clearance must be 1–10 seconds and all-red clearance 0–5 seconds.")
        config["signal"] = {
            "min_green_seconds": minimum,
            "max_green_seconds": maximum,
            "yellow_seconds": yellow_seconds,
            "all_red_seconds": all_red_seconds,
            "green_seconds": green,
            "queue_bonus_seconds_per_vehicle": queue_bonus,
            "max_wait_seconds": max_wait,
        }

        prediction = candidate["prediction"]
        history_days = int(prediction["history_days"])
        min_samples = int(prediction["min_sample_days"])
        horizon = int(prediction["horizon_hours"])
        if not 7 <= history_days <= 365 or not 2 <= min_samples <= 30 or not 1 <= horizon <= 12:
            errors.append("Prediction history, sample count, or horizon is outside the allowed range.")
        config["prediction"] = {
            "history_days": history_days,
            "min_sample_days": min_samples,
            "horizon_hours": horizon,
        }

        cameras = candidate.get("cameras", {})
        if not isinstance(cameras, dict) or set(cameras) - set(APPROACHES):
            errors.append("Camera settings may only contain North, South, East, and West.")
            cameras = {}
        normalized_cameras = {}
        for approach, value in cameras.items():
            if not isinstance(value, dict):
                errors.append(f"{approach} camera settings must be an object.")
                continue
            source = str(value.get("source", "")).strip()
            line = float(value.get("count_line_y", 0.72))
            lanes = value.get("lanes", {})
            if len(source) > 300 or (source and "://" in source):
                errors.append(f"{approach} source must be a local path or camera index.")
            if not math.isfinite(line) or not 0.05 <= line <= 0.95:
                errors.append(f"{approach} count line must be between 0.05 and 0.95.")
            if not isinstance(lanes, dict):
                errors.append(f"{approach} lanes must be a lane-name-to-polygon object.")
                lanes = {}
            for lane_name, vertices in lanes.items():
                try:
                    valid = len(vertices) >= 3 and all(
                        len(point) == 2 and all(0 <= float(axis) <= 1 for axis in point)
                        for point in vertices
                    )
                except (TypeError, ValueError):
                    valid = False
                if not valid:
                    errors.append(f"{approach}/{lane_name} must have 3+ normalized [x,y] vertices.")
            normalized_cameras[approach] = {
                "source": source,
                "count_line_y": line,
                "lanes": lanes,
            }
        config["cameras"] = normalized_cameras
    except (KeyError, TypeError, ValueError, OverflowError):
        errors.append("Configuration is missing a required setting or has an invalid value.")
    return (None, errors) if errors else (config, [])


def get_config(refresh=False):
    global _config, _loaded
    if refresh or not _loaded:
        stored = db_operations.get_system_config()
        if stored:
            normalized, errors = validate_config(stored)
            if normalized and not errors:
                _config = normalized
        _loaded = True
    return deepcopy(_config)


def save_config(candidate):
    global _config, _loaded
    normalized, errors = validate_config(candidate)
    if errors:
        return False, errors
    if not db_operations.save_system_config(normalized):
        return False, ["Could not save settings to MySQL. Check the database connection and Phase 3 migration."]
    _config = normalized
    _loaded = True
    return True, []
