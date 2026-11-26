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