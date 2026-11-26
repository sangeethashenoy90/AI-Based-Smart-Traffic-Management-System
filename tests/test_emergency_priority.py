from control.signal_controller import SignalController
from control.emergency_priority import EmergencyPriorityManager


def test_emergency_priority_activation():
    controller = SignalController()
    manager = EmergencyPriorityManager(controller)

    manager.activate_priority(
        "Approach A",
        "ambulance",
        extended_duration=30
    )

    assert manager.active_event is not None
    assert manager.active_event["approach"] == "Approach A"
    assert manager.active_event["vehicle_type"] == "ambulance"

    result = controller.decide_signal(
        "Approach B",
        "Low"
    )

    assert result["approach"] == "Approach A"
    assert result["duration"] == 30
    assert result["mode"] == "manual"


def test_emergency_priority_clears():
    controller = SignalController()
    manager = EmergencyPriorityManager(controller)

    manager.activate_priority(
        "Approach A",
        "ambulance",
        extended_duration=30
    )

    # Priority should remain active for the first 9 misses.
    for _ in range(9):
        manager.clear_priority_if_gone(None)

    assert manager.active_event is not None

    # Priority should clear after the 10th consecutive miss.
    manager.clear_priority_if_gone(None)

    assert manager.active_event is None


def test_priority_not_cleared_when_detection_exists():
    controller = SignalController()
    manager = EmergencyPriorityManager(controller)

    manager.activate_priority(
        "Approach A",
        "ambulance",
        extended_duration=30
    )

    manager.clear_priority_if_gone(
        {"vehicle_type": "ambulance"}
    )

    assert manager.active_event is not None
    assert controller.current_mode == "manual"

def test_priority_resets_when_detection_returns():
    controller = SignalController()
    manager = EmergencyPriorityManager(controller)

    manager.activate_priority(
        "Approach A",
        "ambulance",
        extended_duration=30
    )

    # Simulate 5 missed detections.
    for _ in range(5):
        manager.clear_priority_if_gone(None)

    # Emergency vehicle is detected again.
    manager.clear_priority_if_gone({
        "vehicle_type": "ambulance"
    })

    assert manager.missed_detection_count == 0
    assert manager.active_event is not None