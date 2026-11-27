from copy import deepcopy

from control.system_config import DEFAULT_CONFIG, validate_config


def test_default_configuration_is_valid():
    normalized, errors = validate_config(DEFAULT_CONFIG)
    assert errors == []
    assert normalized["signal"]["max_green_seconds"] == 45


def test_rejects_invalid_density_order_and_green_limits():
    config = deepcopy(DEFAULT_CONFIG)
    config["density_thresholds"] = {"low_max": 8, "medium_max": 4}
    config["signal"]["min_green_seconds"] = 40
    config["signal"]["max_green_seconds"] = 20
    normalized, errors = validate_config(config)
    assert normalized is None
    assert any("Density thresholds" in error for error in errors)
    assert any("Green limits" in error for error in errors)


def test_rejects_remote_camera_sources_and_invalid_lane_polygons():
    config = deepcopy(DEFAULT_CONFIG)
    config["cameras"] = {
        "North": {
            "source": "rtsp://example.invalid/camera",
            "count_line_y": 0.5,
            "lanes": {"lane_1": [[0, 0], [2, 0], [1, 1]]},
        }
    }
    normalized, errors = validate_config(config)
    assert normalized is None
    assert any("local path" in error for error in errors)
    assert any("normalized" in error for error in errors)
