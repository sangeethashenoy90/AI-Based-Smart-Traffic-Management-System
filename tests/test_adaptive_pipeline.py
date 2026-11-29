from pathlib import Path

import pytest

from ai.density_calculator import TrafficDemandSmoother
from ai.video_capture import detection_size_for_frame, fit_frame
from control.signal_controller import SignalController, SignalPhaseClock
from control.traffic_priority import TrafficPriorityManager
import control.traffic_engine as traffic_engine


def test_demand_smoothing_uses_recent_observations_and_lanes_independently():
    smoother = TrafficDemandSmoother(window_size=5)
    assert smoother.update(8, {"left": 6, "right": 2}) == (8.0, {"left": 6.0, "right": 2.0})
    total, lanes = smoother.update(0, {"left": 0, "right": 0})
    assert total == 4.0
    assert lanes == {"left": 3.0, "right": 1.0}
    total, _ = smoother.update(0, {"left": 0, "right": 0})
    assert total == pytest.approx(8 / 3)


def test_density_responds_to_sustained_traffic_change_without_one_frame_spikes():
    from ai.density_calculator import calculate_density

    smoother = TrafficDemandSmoother(window_size=5)
    levels = []
    for count in (2, 2, 12, 2, 2, 12, 12, 12, 12):
        average, _ = smoother.update(count)
        levels.append(calculate_density({"vehicle": round(average)})[0])
    assert levels[:5] == ["Low", "Low", "Medium", "Medium", "Medium"]
    assert levels[-1] == "High"


def test_portrait_camera_frames_are_letterboxed_instead_of_stretched():
    import numpy as np

    source = np.full((384, 216, 3), 127, dtype=np.uint8)
    fitted = fit_frame(source, 1280, 720)
    assert fitted.shape == (720, 1280, 3)
    assert np.all(fitted[:, :437] == 0)
    assert np.all(fitted[:, 842:] == 0)
    assert np.all(fitted[:, 437:842] == 127)
    assert detection_size_for_frame(source) == 640
    assert detection_size_for_frame(np.zeros((720, 1280, 3), dtype=np.uint8)) == 640


def test_configured_video_sources_assign_four_distinct_normal_videos(monkeypatch):
    monkeypatch.setattr(traffic_engine, "get_config", lambda: {"cameras": {}})
    sources = traffic_engine._resolve_video_sources()
    assert set(sources) == {"North", "South", "East", "West"}
    paths = [Path(sources[road]["path"]).resolve() for road in traffic_engine.APPROACHES]
    assert len(set(paths)) == 4
    assert all(path.is_file() for path in paths)
    assert all(not sources[road]["is_demo_feed"] for road in traffic_engine.APPROACHES)
    assert all(traffic_engine._runtime[road]["tracker"].line_axis == "y"
               for road in traffic_engine.APPROACHES)


def test_camera_source_config_only_reconfigures_the_changed_approach(monkeypatch):
    monkeypatch.setattr(traffic_engine, "get_config", lambda: {"cameras": {}})
    current = traffic_engine._resolve_video_sources()
    for road in traffic_engine.APPROACHES:
        monkeypatch.setitem(traffic_engine._runtime[road], "video_info", dict(current[road]))
        monkeypatch.setitem(traffic_engine._runtime[road], "source_generation", 0)
    north_source = "data/traffic_videos/traffic1.mp4"
    config = {
        "cameras": {
            road: {"source": str(current[road]["path"]), "count_line_y": 0.72}
            for road in traffic_engine.APPROACHES
        }
    }
    config["cameras"]["North"]["source"] = north_source
    monkeypatch.setattr(traffic_engine, "get_config", lambda: config)
    monkeypatch.setattr(traffic_engine, "_refresh_forecasts", lambda: None)
    before = {
        road: traffic_engine._runtime[road].get("source_generation", 0)
        for road in traffic_engine.APPROACHES
    }

    traffic_engine.apply_runtime_config(config)

    assert traffic_engine._runtime["North"]["video_info"]["path"] == north_source
    assert traffic_engine._runtime["North"]["source_generation"] == before["North"] + 1
    for road in ("South", "East", "West"):
        assert traffic_engine._runtime[road]["source_generation"] == before[road]


def test_active_emergency_camera_source_change_waits_until_priority_clears(monkeypatch):
    monkeypatch.setattr(traffic_engine, "get_config", lambda: {"cameras": {}})
    current = traffic_engine._resolve_video_sources()
    for road in traffic_engine.APPROACHES:
        monkeypatch.setitem(traffic_engine._runtime[road], "video_info", dict(current[road]))
        monkeypatch.setitem(traffic_engine._runtime[road], "source_generation", 0)
        monkeypatch.setitem(traffic_engine._runtime[road], "pending_video_info", None)
    monkeypatch.setitem(traffic_engine.STATE, "emergency", {
        "active": True, "approach": "North", "vehicle_type": "ambulance",
    })
    config = {
        "cameras": {
            road: {"source": str(current[road]["path"]), "count_line_y": 0.72}
            for road in traffic_engine.APPROACHES
        }
    }
    desired_north = "data/traffic_videos/traffic1.mp4"
    config["cameras"]["North"]["source"] = desired_north
    monkeypatch.setattr(traffic_engine, "get_config", lambda: config)
    monkeypatch.setattr(traffic_engine, "_refresh_forecasts", lambda: None)

    result = traffic_engine.apply_runtime_config(config)

    assert result["pending"] == ["North"]
    assert traffic_engine._runtime["North"]["video_info"]["path"] == current["North"]["path"]
    assert traffic_engine._runtime["North"]["pending_video_info"]["path"] == desired_north
    assert traffic_engine._runtime["North"]["source_generation"] == 0
    assert all(traffic_engine._runtime[road]["source_generation"] == 0
               for road in ("South", "East", "West"))


def test_green_allocation_increases_with_smoothed_demand_and_empty_gets_minimum():
    controller = SignalController()
    settings = {
        "min_green_seconds": 10,
        "max_green_seconds": 45,
        "green_seconds": {"Low": 15, "Medium": 25, "High": 40},
        "queue_bonus_seconds_per_vehicle": 1,
    }
    thresholds = {"low_max": 3, "medium_max": 7}
    empty = controller.calculate_green_duration("Low", vehicle_count=0, settings=settings)
    low = controller.calculate_green_duration("Low", vehicle_count=2, settings=settings)
    medium = controller.calculate_green_duration("Medium", vehicle_count=6, settings=settings)
    high = controller.calculate_green_duration("High", vehicle_count=12, settings=settings)
    assert (empty, low, medium, high) == (10, 15, 28, 45)
    assert min(empty, low, medium, high) >= settings["min_green_seconds"]
    assert max(empty, low, medium, high) <= settings["max_green_seconds"]


def test_emergency_hold_with_no_remaining_duration_is_safe_for_camera_overlay():
    import numpy as np

    snapshot = {
        "approaches": {"North": {"total": 1, "density": "Low", "is_demo_feed": False}},
        "signal": {
            "approach": "North", "phase": "green", "mode": "emergency",
            "remaining": None, "duration": None,
        },
        "emergency": {"active": True, "approach": "North", "vehicle_type": "ambulance"},
    }
    frame = np.zeros((120, 240, 3), dtype=np.uint8)
    traffic_engine._draw_overlay(frame, [], "North", snapshot)


def test_first_sequence_is_ranked_from_live_demand_and_serves_every_approach_once(monkeypatch):
    monkeypatch.setattr(traffic_engine, "get_config", lambda: {
        "signal": {
            "min_green_seconds": 10,
            "max_green_seconds": 45,
            "yellow_seconds": 3,
            "all_red_seconds": 1,
            "green_seconds": {"Low": 15, "Medium": 25, "High": 40},
            "queue_bonus_seconds_per_vehicle": 1,
            "max_wait_seconds": 120,
        },
        "density_thresholds": {"low_max": 3, "medium_max": 7},
    })
    monkeypatch.setattr(traffic_engine, "_traffic_priority_manager", TrafficPriorityManager())
    traffic = {
        "North": {"total": 20, "demand_count": 18, "density": "High"},
        "South": {"total": 1, "demand_count": 1, "density": "Low"},
        "East": {"total": 5, "demand_count": 5, "density": "Medium"},
        "West": {"total": 0, "demand_count": 0, "density": "Low"},
    }
    plan = traffic_engine._build_sequence_plan(traffic)
    assert plan[0]["approach"] == "North"
    assert plan[0]["priority_score"] is not None
    assert len({phase["approach"] for phase in plan}) == 4
    for current_index, expected_approach in enumerate(("East", "South", "West")):
        pending, next_index, refreshed = traffic_engine._plan_next_normal_turn(
            plan, current_index, lambda: pytest.fail("round refreshed before all four turns")
        )
        assert not refreshed
        assert pending is plan
        assert pending[next_index]["approach"] == expected_approach


def test_sequence_priority_and_green_allocations_recalculate_from_new_demand(monkeypatch):
    monkeypatch.setattr(traffic_engine, "get_config", lambda: {
        "signal": {
            "min_green_seconds": 10,
            "max_green_seconds": 45,
            "yellow_seconds": 3,
            "all_red_seconds": 1,
            "green_seconds": {"Low": 15, "Medium": 25, "High": 40},
            "queue_bonus_seconds_per_vehicle": 1,
            "max_wait_seconds": 120,
        },
        "density_thresholds": {"low_max": 3, "medium_max": 7},
    })
    monkeypatch.setattr(traffic_engine, "_traffic_priority_manager", TrafficPriorityManager())

    traffic = {
        road: {"total": count, "control_count": count,
               "density": "Low" if count <= 3 else "Medium" if count <= 7 else "High"}
        for road, count in zip(traffic_engine.APPROACHES, (3, 12, 5, 8))
    }
    first = traffic_engine._build_sequence_plan(traffic)
    assert [phase["approach"] for phase in first] == ["South", "West", "East", "North"]
    assert sorted(phase["approach"] for phase in first) == sorted(traffic_engine.APPROACHES)
    assert {phase["approach"]: phase["duration"] for phase in first} == {
        "North": 15, "South": 40, "East": 25, "West": 40
    }

    changed = {road: dict(data) for road, data in traffic.items()}
    changed["North"].update(control_count=15, total=15, density="High")
    changed["South"].update(control_count=1, total=1, density="Low")
    second = traffic_engine._build_sequence_plan(changed)
    assert [phase["approach"] for phase in second] != [phase["approach"] for phase in first]
    by_road_first = {phase["approach"]: phase["duration"] for phase in first}
    by_road_second = {phase["approach"]: phase["duration"] for phase in second}
    assert by_road_second["North"] > by_road_first["North"]
    assert by_road_second["South"] < by_road_first["South"]
    next_cycle, next_index, refreshed = traffic_engine._plan_next_normal_turn(
        first, 3, lambda: traffic_engine._build_sequence_plan(changed)
    )
    assert refreshed and next_index == 0
    assert [phase["approach"] for phase in next_cycle] == [
        phase["approach"] for phase in second
    ]


def test_signal_sequence_uses_smoothed_measurements_not_historical_forecasts(monkeypatch):
    monkeypatch.setattr(traffic_engine, "get_config", lambda: {
        "signal": {
            "min_green_seconds": 10,
            "max_green_seconds": 45,
            "green_seconds": {"Low": 15, "Medium": 25, "High": 40},
            "queue_bonus_seconds_per_vehicle": 1,
            "max_wait_seconds": 120,
        },
        "density_thresholds": {"low_max": 3, "medium_max": 7},
    })
    monkeypatch.setattr(traffic_engine, "_traffic_priority_manager", TrafficPriorityManager())
    traffic = {
        "North": {"control_count": 1, "density": "Low", "predicted_density": "High"},
        "South": {"control_count": 4, "density": "Medium", "predicted_density": "Low"},
        "East": {"control_count": 0, "density": "Low", "predicted_density": "High"},
        "West": {"control_count": 2, "density": "Low", "predicted_density": "Low"},
    }
    plan = traffic_engine._build_sequence_plan(traffic)
    assert plan[0]["approach"] == "South"
    durations = {phase["approach"]: phase["duration"] for phase in plan}
    assert durations["North"] == 15
    assert durations["East"] == 15


def test_projected_waits_include_clearance_and_each_scheduled_approach():
    plan = [
        {"approach": "North", "duration": 20},
        {"approach": "South", "duration": 15},
        {"approach": "East", "duration": 10},
        {"approach": "West", "duration": 10},
    ]
    waits = traffic_engine._waiting_times_for_plan(plan, 8, 3, 1)
    assert waits == {"North": 0, "South": 12.0, "East": 31.0, "West": 45.0}
    transition_waits = traffic_engine._waiting_times_for_transition(
        plan, "yellow", 3, 3, 1, target_index=0
    )
    assert transition_waits == {"North": 4.0, "South": 28.0, "East": 47.0, "West": 61.0}
    all_red_waits = traffic_engine._waiting_times_for_transition(
        plan, "all_red", 0.5, 3, 1, target_index=1
    )
    assert all_red_waits == {"North": 47.5, "South": 0.5, "East": 19.5, "West": 33.5}


def test_red_waits_cover_all_approaches_through_the_round_schedule():
    plan = [
        {"approach": "South", "duration": 16},
        {"approach": "West", "duration": 12},
        {"approach": "North", "duration": 30},
        {"approach": "East", "duration": 10},
    ]
    waits = traffic_engine._waiting_times_for_plan(plan, 20, 3, 1, current_index=2)
    assert waits == {"North": 0, "South": 38.0, "East": 24.0, "West": 58.0}


def test_round_recalculation_only_runs_after_fourth_turn_and_uses_new_plan():
    current = [{"approach": road, "duration": 12} for road in ("East", "North", "West", "South")]
    recalculations = []
    replacement = [{"approach": road, "duration": 18} for road in ("West", "South", "East", "North")]

    for index in range(3):
        plan, next_index, completed = traffic_engine._plan_next_normal_turn(
            current, index, lambda: recalculations.append("unexpected")
        )
        assert plan is current
        assert next_index == index + 1
        assert not completed
    plan, next_index, completed = traffic_engine._plan_next_normal_turn(
        current, 3, lambda: (recalculations.append("fresh snapshot") or replacement)
    )
    assert completed
    assert recalculations == ["fresh snapshot"]
    assert (next_index, [phase["approach"] for phase in plan]) == (
        0, ["West", "South", "East", "North"]
    )


def test_green_yellow_all_red_next_green_phase_clock_sequence():
    now = [10.0]
    clock = SignalPhaseClock(clock=lambda: now[0])
    phase = "green"
    clock.start(5)
    now[0] += 5
    assert clock.remaining() == 0
    phase = traffic_engine._next_normal_phase(phase)
    assert phase == "yellow"
    clock.start(3)
    now[0] += 3
    assert clock.remaining() == 0
    phase = traffic_engine._next_normal_phase(phase)
    assert phase == "all_red"
    clock.start(1)
    now[0] += 1
    assert clock.remaining() == 0
    phase = traffic_engine._next_normal_phase(phase)
    clock.start(14)
    assert phase == "green"
    assert clock.remaining() == 14


def test_signal_state_snapshot_includes_server_clock_anchor():
    snapshot = traffic_engine.get_state_snapshot()
    assert isinstance(snapshot["server_time"], (int, float))
    assert snapshot["signal"]["updated_at"] > 0


@pytest.mark.parametrize("approach", ("North", "South", "East", "West"))
def test_emergency_priority_keeps_safe_clearance_before_other_approach_green(approach):
    if approach == "North":
        assert traffic_engine._select_emergency_transition(
            "North", "green", "North", yellow_seconds=3
        ) == ("green", 0.0)
    else:
        assert traffic_engine._select_emergency_transition(
            "North", "green", approach, yellow_seconds=3
        ) == ("yellow", 3.0)
    assert traffic_engine._select_emergency_transition(
        "North", "yellow", approach, current_remaining=1.25, yellow_seconds=3
    ) == ("yellow", 1.25)
    assert traffic_engine._select_emergency_transition(
        None, "all_red", approach, current_remaining=0.5, yellow_seconds=3
    ) == ("all_red", 0.5)


def test_emergency_wait_estimate_includes_remaining_clearance():
    assert traffic_engine._emergency_waiting_times("yellow", "East", 2.5, 1) == {
        "North": None, "South": None, "East": 3.5, "West": None,
    }
    assert traffic_engine._emergency_waiting_times("all_red", "West", 0.5, 1)["West"] == 0.5
    assert traffic_engine._emergency_waiting_times("green", "North", 0, 1)["North"] == 0


def test_emergency_priority_uses_elapsed_time_and_stale_detection_cannot_hold_forever():
    assert traffic_engine._emergency_elapsed_seconds(100.0, 142.5) == 42.5
    assert traffic_engine._emergency_elapsed_seconds(None, 142.5) is None
    assert not traffic_engine._emergency_scan_is_stale(100.0, 100.0 + traffic_engine.EMERGENCY_SCAN_STALE_SECONDS)
    assert traffic_engine._emergency_scan_is_stale(100.0, 101.0 + traffic_engine.EMERGENCY_SCAN_STALE_SECONDS)


def test_green_decision_reason_records_observed_demand_and_prediction():
    reason = traffic_engine._green_allocation_reason(
        {"reason": "North selected by traffic priority."},
        {"control_count": 8, "density": "High", "predicted_density": "High"},
        42,
    )
    assert "42s" in reason
    assert "8 smoothed demand vehicles" in reason
    assert "measured High density" in reason
    assert "Historical prediction: High" in reason


@pytest.mark.parametrize("approach", ("North", "South", "East", "West"))
def test_green_duration_is_a_phase_allocation_not_recomputed_from_each_frame(approach):
    now = [100.0]
    clock = SignalPhaseClock(clock=lambda: now[0])
    allocated = clock.start(24)
    # New detections alter demand, but the running phase clock is unchanged.
    for _frame_count in (0, 18, 2, 25):
        now[0] += 1
        assert clock.duration == allocated == 24
        assert clock.remaining() == 24 - (now[0] - 100.0)
    assert clock.remaining() == 20
