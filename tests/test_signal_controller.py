from control.signal_controller import SignalController


def test_low_density_signal():
    controller = SignalController()

    assert controller.calculate_green_duration("Low") == 15


def test_medium_density_signal():
    controller = SignalController()

    assert controller.calculate_green_duration("Medium") == 25


def test_high_density_signal():
    controller = SignalController()

    assert controller.calculate_green_duration("High") == 40


def test_unknown_density_uses_minimum():
    controller = SignalController()

    assert controller.calculate_green_duration("Unknown") == 10


def test_manual_override():
    controller = SignalController()

    controller.set_manual_override(
        "Approach A",
        30
    )

    result = controller.decide_signal(
        "Approach B",
        "High"
    )

    assert result["approach"] == "Approach A"
    assert result["duration"] == 30
    assert result["mode"] == "manual"


def test_prediction_and_queue_raise_green_without_crossing_limits():
    controller = SignalController()
    settings = {
        "min_green_seconds": 10,
        "max_green_seconds": 45,
        "green_seconds": {"Low": 15, "Medium": 25, "High": 40},
        "queue_bonus_seconds_per_vehicle": 2,
    }
    duration = controller.calculate_green_duration(
        "Low", vehicle_count=20, predicted_density="High", settings=settings,
        density_thresholds={"low_max": 3, "medium_max": 7}
    )
    assert duration == 45
