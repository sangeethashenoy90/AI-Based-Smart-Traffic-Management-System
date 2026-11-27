from datetime import datetime, timedelta

import pytest

from evaluation.metrics import count_metrics, detection_metrics, intersection_over_union
from evaluation.signal_replay import compare_policies, replay_signal_policy
from reports.pdf_export import build_pdf
from control.emergency_priority import EmergencyPriorityManager
from control.signal_controller import SignalController


def test_detection_metrics_measure_tp_fp_fn_and_map():
    samples = [{
        "image": "frame-1",
        "ground_truth": [{"class": "car", "box": (0, 0, 10, 10)},
                         {"class": "bus", "box": (20, 20, 30, 30)}],
        "predictions": [{"class": "car", "confidence": .9, "box": (0, 0, 10, 10)},
                        {"class": "bus", "confidence": .8, "box": (40, 40, 50, 50)}],
    }]
    metrics = detection_metrics(samples)
    assert metrics["status"] == "measured"
    assert metrics["per_class"]["car"]["precision"] == 1
    assert metrics["per_class"]["car"]["recall"] == 1
    assert metrics["per_class"]["bus"]["false_negatives"] == 1
    assert metrics["per_class"]["bus"]["false_positives"] == 1
    assert metrics["map50"] == .5
    assert intersection_over_union((0, 0, 10, 10), (0, 0, 10, 10)) == 1


def test_unannotated_vision_data_and_missing_manual_counts_are_unavailable():
    assert detection_metrics([])["status"] == "unavailable"
    assert count_metrics(None, None)["status"] == "unavailable"
    result = count_metrics({"North": 10, "South": 5}, {"North": 9, "South": 5})
    assert result["accuracy"] == pytest.approx(14 / 15)


def test_signal_replay_uses_real_passage_timestamps_and_returns_four_approaches():
    start = datetime(2025, 1, 1, 8)
    rows = [
        {"approach": "North", "crossed_at": start + timedelta(seconds=second)}
        for second in (0, 1, 2, 3, 4, 5)
    ] + [{"approach": "West", "crossed_at": start + timedelta(seconds=1)}]
    result = compare_policies(rows, vehicles_per_green_second=.5)
    assert result["status"] == "measured_replay"
    assert set(result["adaptive"]["approaches"]) == {"North", "South", "East", "West"}
    assert result["adaptive"]["source_records"] == len(rows)
    assert "not observed field" in result["adaptive"]["assumptions"]["interpretation"]


def test_signal_replay_has_no_result_without_records_and_enforces_safety_bounds():
    assert replay_signal_policy([], "fixed")["status"] == "unavailable"
    with pytest.raises(ValueError):
        replay_signal_policy([], "adaptive", fixed_green_seconds=60)


def test_pdf_export_is_a_valid_pdf_container():
    content = build_pdf(["Traffic report", "No records available"])
    assert content.startswith(b"%PDF-1.4")
    assert b"xref" in content and content.endswith(b"%%EOF\n")


@pytest.mark.parametrize("approach", ("North", "South", "East", "West"))
@pytest.mark.parametrize("vehicle_type", ("ambulance", "fire_truck", "police"))
def test_emergency_priority_accepts_all_vehicle_types_on_each_approach(approach, vehicle_type):
    controller = SignalController()
    manager = EmergencyPriorityManager(controller)
    manager.activate_priority(approach, vehicle_type, extended_duration=30)
    decision = controller.decide_signal("North", "Low")
    assert manager.active_event["approach"] == approach
    assert manager.active_event["vehicle_type"] == vehicle_type
    assert decision["approach"] == approach
    assert decision["mode"] == "manual"
