import pytest
import time

from control.traffic_priority import TrafficPriorityManager


@pytest.fixture
def manager():
    return TrafficPriorityManager()


def test_highest_traffic_road_selected(manager):

    traffic_data = {
        "North": {"total": 18, "density": "High"},
        "South": {"total": 5, "density": "Low"},
        "East": {"total": 9, "density": "Medium"},
        "West": {"total": 3, "density": "Low"}
    }

    result = manager.select_approach(traffic_data)

    assert result["approach"] == "North"
    assert result["mode"] == "adaptive"


def test_emergency_priority(manager):

    traffic_data = {
        "North": {"total": 20, "density": "High"},
        "South": {"total": 5, "density": "Low"},
        "East": {"total": 10, "density": "Medium"},
        "West": {"total": 3, "density": "Low"}
    }

    emergency = {
        "approach": "South",
        "vehicle_type": "ambulance"
    }

    result = manager.select_approach(
        traffic_data,
        emergency
    )

    assert result["approach"] == "South"
    assert result["mode"] == "emergency"


def test_equal_traffic(manager):

    traffic_data = {
        "North": {"total": 5, "density": "Low"},
        "South": {"total": 5, "density": "Low"},
        "East": {"total": 5, "density": "Low"},
        "West": {"total": 5, "density": "Low"}
    }

    result = manager.select_approach(traffic_data)

    assert result["approach"] in [
        "North", "South", "East", "West"
    ]


def test_priority_score(manager):

    score = manager.calculate_priority_score(
        vehicle_count=10,
        density="High",
        waiting_time=30
    )

    assert score == 50


def test_invalid_emergency_approach(manager):

    emergency = {
        "approach": "Unknown",
        "vehicle_type": "ambulance"
    }

    with pytest.raises(ValueError):
        manager.select_approach({}, emergency)


def test_decision_contains_explanation(manager):

    traffic_data = {
        "North": {"total": 15, "density": "High"},
        "South": {"total": 4, "density": "Low"},
        "East": {"total": 8, "density": "Medium"},
        "West": {"total": 2, "density": "Low"}
    }

    result = manager.select_approach(traffic_data)

    assert "reason" in result
    assert "score" in result
    assert "vehicles" in result


def test_overdue_approach_gets_fairness_priority(manager):
    manager.max_wait_seconds = 60
    manager.last_served["West"] = time.monotonic() - 90
    data = {
        "North": {"total": 50, "density": "High"},
        "South": {"total": 10, "density": "Medium"},
        "East": {"total": 4, "density": "Low"},
        "West": {"total": 0, "density": "Low"},
    }
    result = manager.select_approach(data, exclude_approach="East")
    assert result["approach"] == "West"
    assert result["mode"] == "fairness"


def test_overdue_selection_prefers_live_demand_when_multiple_roads_are_overdue(manager):
    manager.max_wait_seconds = 60
    old = time.monotonic() - 90
    for approach in ("North", "South", "East", "West"):
        manager.last_served[approach] = old
    data = {
        "North": {"control_count": 4, "density": "Low"},
        "South": {"control_count": 15, "density": "High"},
        "East": {"control_count": 9, "density": "High"},
        "West": {"control_count": 12, "density": "High"},
    }
    assert manager.select_approach(data)["approach"] == "South"
