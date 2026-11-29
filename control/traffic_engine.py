import os
import threading
import time
import datetime
import cv2

from ai.video_capture import open_video_source, fit_frame, detection_size_for_frame
from ai.detector import detect_vehicles
from ai.classifier_counter import count_vehicle_types
from ai.density_calculator import calculate_density, TrafficDemandSmoother
from ai.tracker import VehicleTracker, lane_counts, accumulate_passages
from ai.lane_config import lane_regions_for, count_line_for
from ai.lane_config import configured_count_line_for
from ai.emergency_detector import (
    detect_emergency_vehicle,
)

from control.signal_controller import SignalController, SignalPhaseClock
from control.emergency_priority import EmergencyPriorityManager
from control.traffic_priority import TrafficPriorityManager
from control.system_config import get_config

from alerts import alert_manager
from db import db_operations
from reports.traffic_analytics import predict_next_hours


APPROACHES = [
    "North",
    "South",
    "East",
    "West",
]

DB_LOG_INTERVAL_SECONDS = 5
PREDICTION_REFRESH_SECONDS = 60
EMERGENCY_SCAN_STALE_SECONDS = 15

VIDEO_SOURCE_CONFIG = {
    "North": "data/emergency_videos/ambulance1.mp4",
    "South": "data/traffic_videos/traffic1.mp4",
    "East": "data/traffic_videos/traffic2.mp4",
    "West": "data/traffic_videos/traffic4.mp4",
}

FALLBACK_DEMO_VIDEO = (
    "data/traffic_videos/traffic1.mp4"
)

# YOLO processing interval.
# Each road is processed periodically while
# camera playback continues independently.
AI_INTERVAL_SECONDS = 0.5


def _resolve_video_sources():

    resolved = {}
    camera_settings = get_config().get("cameras", {})

    for approach, path in VIDEO_SOURCE_CONFIG.items():

        configured_source = camera_settings.get(approach, {}).get("source")
        path = configured_source or path
        if isinstance(path, str) and path.isdigit():
            resolved[approach] = {"path": int(path), "is_demo_feed": False}
            continue

        if os.path.exists(path):

            resolved[approach] = {
                "path": path,
                "is_demo_feed": False
            }

        else:

            if configured_source:
                resolved[approach] = {
                    "path": configured_source,
                    "is_demo_feed": False
                }
                continue

            resolved[approach] = {
                "path": FALLBACK_DEMO_VIDEO,
                "is_demo_feed": True
            }

    return resolved


STATE = {

    "approaches": {

        approach: {

            "counts": {},

            "density": "Low",

            "total": 0,

            "lane_counts": None,
            "lane_density": None,
            "density_source": "vehicle_count_threshold",
            "flow_counts": {},
            "last_updated": None,
            "lane_regions_configured": False,
            "lane_total": None,
            "density_vehicle_count": 0,
            "demand_count": 0,
            "source_label": None,

            "is_demo_feed": True

        }

        for approach in APPROACHES
    },

    "signal": {
        "approach": None,
        "duration": None,
        "mode": "starting",
        "phase": "all_red",
        "transition_target": None,
        "remaining": None,
        "waiting_times": {
            approach: None
            for approach in APPROACHES
        },
        "priority_score": None,
        "decision_reason": "All-red startup while camera measurements initialize",
        "phase_id": 0,
        "next_approach": None,
        "next_duration": None,
        "next_priority_score": None,
        "next_density": None,
        "green_allocations": {},
        "updated_at": time.time()
    },

    "emergency": {

        "active": False,

        "vehicle_type": None,

        "approach": None,

        "confidence": None,
        "started_at": None,
        "elapsed_seconds": 0.0

    },

    "predictions": [],
    "prediction_error": None,

    "frame_jpeg": None,

    "frames": {

        approach: None

        for approach in APPROACHES

    },

    "frame_versions": {
        approach: 0
        for approach in APPROACHES
    }

}


_state_lock = threading.Lock()

_signal_controller = SignalController()

_traffic_priority_manager = TrafficPriorityManager()

_emergency_manager = (
    EmergencyPriorityManager(
        _signal_controller
    )
)


# --------------------------------------------------
# Per-road runtime storage
# --------------------------------------------------

_runtime = {

    approach: {

        "frame": None,

        "detections": [],

        "emergency_box": None,

        "emergency_detection": None,
        "emergency_observed_at": None,

        "last_ai_time": 0,

        "tracker": VehicleTracker(
            max_distance=120 if approach == "North" else 90,
            line_y=count_line_for(approach),
            line_axis="y",
            line_x=0.45,
        ),

        "flow_counts": {},

        "camera_status": "starting",
        "video_info": None,
        "pending_video_info": None,
        "source_generation": 0,
        "camera_last_frame_at": None,
        "frames_received": 0,
        "frame_ready": threading.Event(),
        "last_inference_seconds": None,
        "last_processing_seconds": None,
        "detection_fps": 0.0,
        "last_error": None,
        "error_count": 0,
        "last_successful_inference_at": None,
        "inference_samples": 0,
        "demand_smoother": TrafficDemandSmoother(window_size=5),
        "inference_imgsz": 320,

        "lock": threading.Lock(),

        "running": True

    }

    for approach in APPROACHES

}

_engine_started = False

_engine_start_lock = threading.Lock()

# The control worker owns this plan. Its first entry is the active phase;
# the following entries let clients display a server-authoritative wait time.
_planned_phases = []
_emergency_detection_snapshot_lock = threading.Lock()
_emergency_detection_snapshot = {"sequence": 0, "detections": {}, "completed_at": None}


# --------------------------------------------------
# Overlay
# --------------------------------------------------

def _draw_overlay(
    frame,
    detections,
    approach_name,
    snapshot,
    emergency_box=None,
    count_line_y=0.72
):

    for det in detections:

        x1, y1, x2, y2 = det["box"]

        track_label = f' #{det["track_id"]}' if det.get("track_id") is not None else ""
        label = (
            f'{det["class"]}{track_label} '
            f'{det["confidence"]:.2f}'
        )

        cv2.rectangle(
            frame,
            (x1, y1),
            (x2, y2),
            (0, 255, 0),
            2
        )

        cv2.putText(
            frame,
            label,
            (x1, max(20, y1 - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (0, 255, 0),
            2
        )


    data = (
        snapshot["approaches"]
        .get(
            approach_name,
            {}
        )
    )

    count_y = int(frame.shape[0] * count_line_y)
    cv2.line(frame, (0, count_y), (frame.shape[1], count_y), (0, 255, 0), 3)
    cv2.putText(frame, "COUNT LINE", (10, count_y - 8),
                cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 0), 2)

    text = (
        f'{approach_name}: '
        f'{data.get("total", 0)} '
        f'({data.get("density", "Low")})'
    )

    if data.get("is_demo_feed"):

        text += "  [DEMO FEED]"


    cv2.putText(
        frame,
        text,
        (10, 28),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.75,
        (255, 255, 0),
        2
    )


    signal = snapshot["signal"]

    if signal.get("approach") == approach_name:
        phase = signal.get("phase", "green").upper()
        remaining = signal.get("remaining")
        if snapshot.get("emergency", {}).get("active") and phase == "GREEN":
            signal_text = f"Signal: GREEN - PRIORITY ACTIVE ({snapshot['emergency']['vehicle_type']})"
        elif remaining is None:
            signal_text = f"Signal: {phase} ({signal.get('mode', 'unknown')})"
        else:
            signal_text = (
                f"Signal: {phase} - {max(0, float(remaining)):.0f}s "
                f"({signal.get('mode', 'unknown')})"
            )

        cv2.putText(
            frame,
            signal_text,
            (10, 58),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (0, 200, 255),
            2
        )


    emergency = snapshot["emergency"]

    if (
        emergency["active"]
        and emergency["approach"]
        == approach_name
    ):

        emergency_text = (
            f'EMERGENCY: '
            f'{emergency["vehicle_type"]}'
        )

        cv2.putText(
            frame,
            emergency_text,
            (10, 88),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.75,
            (0, 0, 255),
            2
        )
    if emergency_box is not None:

        x1, y1, x2, y2 = emergency_box

        # Expand the bounding box by 15%
        height, width = frame.shape[:2]

        pad_x = max(10, int((x2 - x1) * 0.15))
        pad_y = max(10, int((y2 - y1) * 0.15))

        x1 = max(0, x1 - pad_x)
        y1 = max(0, y1 - pad_y)
        x2 = min(width, x2 + pad_x)
        y2 = min(height, y2 + pad_y)

        cv2.rectangle(
            frame,
            (x1, y1),
            (x2, y2),
            (0, 0, 255),
            5
        )

        cv2.putText(
            frame,
            "EMERGENCY VEHICLE",
            (x1, max(30, y1 - 10)),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.0,
            (0, 0, 255),
            3
        )

# --------------------------------------------------
# Camera worker
# --------------------------------------------------

def _camera_worker(approach, video_info):
    """Read one approach's active source and reopen it after a config change."""
    runtime = _runtime[approach]
    cap = None
    opened_generation = None
    playback_start = time.perf_counter()
    playback_frame_count = 0

    while runtime["running"]:
        with _state_lock:
            emergency_approach = (
                STATE.get("emergency", {}).get("approach")
                if STATE.get("emergency", {}).get("active") else None
            )
        with runtime["lock"]:
            pending_info = runtime.get("pending_video_info")
            if pending_info is not None and emergency_approach != approach:
                runtime["video_info"] = dict(pending_info)
                runtime["pending_video_info"] = None
                runtime["source_generation"] = runtime.get("source_generation", 0) + 1
                runtime["camera_status"] = "reconfiguring"
                runtime["last_error"] = None
            current_info = runtime.get("video_info") or video_info
            generation = runtime.get("source_generation", 0)

        if pending_info is not None and emergency_approach != approach:
            with _state_lock:
                STATE["frames"][approach] = None
                STATE["approaches"][approach]["is_demo_feed"] = current_info["is_demo_feed"]
                STATE["approaches"][approach]["source_label"] = (
                    os.path.basename(str(current_info["path"]))
                    if not isinstance(current_info["path"], int)
                    else f"Camera {current_info['path']}"
                )

        if cap is None or generation != opened_generation:
            if cap is not None:
                cap.release()
            try:
                cap = open_video_source(current_info["path"])
                opened_generation = generation
                video_info = current_info
                fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
                frame_interval = 1.0 / fps if fps > 0 else 1.0 / 30.0
                playback_start = time.perf_counter()
                playback_frame_count = 0
                runtime["camera_status"] = "online"
                runtime["last_error"] = None
                print(f"[CAMERA SOURCE] {approach} -> {current_info['path']}")
            except Exception as err:
                cap = None
                runtime["camera_status"] = "error"
                runtime["last_error"] = str(err)
                runtime["error_count"] += 1
                time.sleep(0.5)
                continue

        ret, frame = cap.read()
        with runtime["lock"]:
            changed_during_read = generation != runtime.get("source_generation", 0)
        if changed_during_read:
            continue
        if not ret:
            if isinstance(video_info["path"], int):
                runtime["camera_status"] = "reconnecting"
                runtime["last_error"] = "Camera read failed; retrying the device."
                time.sleep(0.5)
            else:
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                playback_start = time.perf_counter()
                playback_frame_count = 0
            continue

        inference_imgsz = detection_size_for_frame(frame)
        frame = fit_frame(frame, 1280, 720)
        playback_frame_count += 1
        with runtime["lock"]:
            runtime["frame"] = frame.copy()
            runtime["camera_last_frame_at"] = time.time()
            runtime["frames_received"] += 1
            runtime["frame_ready"].set()
            runtime["camera_status"] = "online"
            runtime["inference_imgsz"] = inference_imgsz
            runtime["last_error"] = None

        sleep_time = playback_start + playback_frame_count * frame_interval - time.perf_counter()
        if sleep_time > 0:
            time.sleep(sleep_time)

    if cap is not None:
        cap.release()
# --------------------------------------------------
# AI worker
# --------------------------------------------------

def _ai_worker(
    approach,
    video_info
):

    last_processed_frame = 0
    while _runtime[approach]["running"]:

        start_time = time.time()

        with _runtime[approach]["lock"]:

            frame = _runtime[approach]["frame"]
            inference_imgsz = _runtime[approach]["inference_imgsz"]
            frame_sequence = _runtime[approach]["frames_received"]

            if frame is not None and frame_sequence != last_processed_frame:

                frame_for_ai = frame.copy()
                last_processed_frame = frame_sequence

            else:

                frame_for_ai = None


        if frame_for_ai is not None:

            try:

                processing_started = time.perf_counter()
                detections = detect_vehicles(
                    frame_for_ai,
                    imgsz=inference_imgsz,
                )
                inference_seconds = time.perf_counter() - processing_started

                track_ids, passages = _runtime[approach]["tracker"].update(
                    detections,
                    frame_for_ai.shape
                )
                tracked_detections = _runtime[approach]["tracker"].visible_tracks()
                # Initialize from this approach's persistent counters on every
                # frame, including frames with no newly crossed vehicles.
                flow_counts = _runtime[approach]["flow_counts"]
                for vehicle_type, track_id in accumulate_passages(
                    flow_counts,
                    detections,
                    track_ids,
                    passages
                ):
                    db_operations.insert_vehicle_passage(
                        approach,
                        vehicle_type,
                        track_id
                    )

                type_counts = count_vehicle_types(detections)
                config = get_config()
                density, total = calculate_density(
                    type_counts,
                    config["density_thresholds"]
                )

                current_lane_counts = lane_counts(
                    detections,
                    frame_for_ai.shape,
                    lane_regions_for(approach)
                )
                lane_total = (
                    sum(current_lane_counts.values())
                    if current_lane_counts is not None else None
                )
                density_vehicle_count = (
                    lane_total if lane_total is not None else total
                )
                if lane_total is not None:
                    demand_value = lane_total
                else:
                    demand_value = total

                # Smooth occupancy over the latest five successful inference
                # frames. The displayed counts remain the current frame's
                # visible vehicles; only demand/density used by control is
                # smoothed to avoid timing changes caused by one-frame noise.
                smoothed_demand, smoothed_lanes = _runtime[approach][
                    "demand_smoother"
                ].update(demand_value, current_lane_counts)
                density, _ = calculate_density(
                    {"vehicle": round(smoothed_demand)}, config["density_thresholds"]
                )

                lane_density = None
                if current_lane_counts is not None:
                    lane_density = {}
                    for lane, lane_average in smoothed_lanes.items():
                        lane_density[lane] = calculate_density(
                            {"vehicle": round(lane_average)}, config["density_thresholds"]
                        )[0]

                with _runtime[approach]["lock"]:

                    previous_inference = _runtime[approach].get(
                        "last_successful_inference_at"
                    )
                    now = time.time()
                    _runtime[approach]["last_inference_seconds"] = (
                        inference_seconds
                    )
                    _runtime[approach]["last_processing_seconds"] = (
                        time.perf_counter() - processing_started
                    )
                    _runtime[approach]["detection_fps"] = (
                        1.0 / max(0.001, now - previous_inference)
                        if previous_inference else 0.0
                    )
                    _runtime[approach]["last_successful_inference_at"] = now
                    _runtime[approach]["inference_samples"] += 1
                    _runtime[approach]["last_error"] = None

                    _runtime[approach][
                        "detections"
                    ] = tracked_detections

                    _runtime[approach][
                        "last_ai_time"
                    ] = time.time()


                with _state_lock:

                    STATE["approaches"][
                        approach
                    ] = {

                        "counts":
                            type_counts,

                        "density":
                            density,

                        "total":
                            total,

                        "lane_counts": current_lane_counts,

                        "lane_total": lane_total,

                        "density_vehicle_count": round(smoothed_demand),
                        "demand_count": round(smoothed_demand),

                        "lane_density": lane_density,

                        "density_source": (
                            "calibrated_lane_regions"
                            if current_lane_counts is not None
                            else "vehicle_count_threshold"
                        ),

                        "flow_counts": dict(flow_counts),

                        "last_updated": datetime.datetime.now().isoformat(),

                        "lane_regions_configured": current_lane_counts is not None,

                        "is_demo_feed":
                            video_info[
                                "is_demo_feed"
                            ],
                        "source_label": (
                            os.path.basename(str(video_info["path"]))
                            if not isinstance(video_info["path"], int)
                            else f"Camera {video_info['path']}"
                        ),

                    }


                alert_manager.check_congestion(
                    approach,
                    density,
                    total
                )

            except Exception as err:

                error_text = str(err)
                with _runtime[approach]["lock"]:
                    _runtime[approach]["detections"] = []
                previous_error = _runtime[approach].get("last_error")
                _runtime[approach]["last_error"] = error_text
                _runtime[approach]["error_count"] += 1
                if error_text != previous_error:
                    db_operations.insert_system_event(
                        "inference", "High", approach, error_text
                    )

                print(
                    f"[AI ERROR] "
                    f"{approach}: {err}"
                )


        elapsed = (
            time.time() - start_time
        )

        sleep_time = max(
            0.05,
            AI_INTERVAL_SECONDS - elapsed
        )

        time.sleep(sleep_time)


# --------------------------------------------------
# Frame encoding worker
# --------------------------------------------------

def _frame_worker(approach):
    runtime = _runtime[approach]
    last_source_sequence = 0
    last_encode_at = 0.0
    minimum_encode_interval = 1.0 / 15.0

    while runtime["running"]:
        if not runtime["frame_ready"].wait(timeout=0.5):
            continue
        runtime["frame_ready"].clear()

        with runtime["lock"]:
            source_sequence = runtime["frames_received"]
            frame = runtime["frame"]
            detections = list(runtime["detections"])
            emergency_box = runtime.get("emergency_box")

        if frame is None or source_sequence == last_source_sequence:
            continue
        last_source_sequence = source_sequence

        now = time.perf_counter()
        if now - last_encode_at < minimum_encode_interval:
            continue

        output_frame = frame.copy()
        with _state_lock:
            snapshot = {
                "approaches": dict(STATE["approaches"]),
                "signal": dict(STATE["signal"]),
                "emergency": dict(STATE["emergency"]),
            }

        _draw_overlay(
            output_frame,
            detections,
            approach,
            snapshot,
            emergency_box,
            configured_count_line_for(approach),
        )

        ok, buffer = cv2.imencode(
            ".jpg",
            output_frame,
            [cv2.IMWRITE_JPEG_QUALITY, 75],
        )
        if ok:
            with _state_lock:
                STATE["frames"][approach] = buffer.tobytes()
                STATE["frame_versions"][approach] += 1
        last_encode_at = time.perf_counter()


# --------------------------------------------------
# Signal + emergency engine
# --------------------------------------------------

def _get_traffic_snapshot():
    with _state_lock:
        prediction_by_approach = {}
        for forecast in STATE["predictions"]:
            if forecast.get("status") == "predicted":
                prediction_by_approach.setdefault(
                    forecast["approach"], forecast.get("predicted_density")
                )
        result = {}
        for approach in APPROACHES:
            data = dict(STATE["approaches"][approach])
            # demand_count uses calibrated lanes when configured and whole-
            # frame occupancy otherwise; lane_total is the unsmoothed display.
            data["control_count"] = data.get(
                "demand_count",
                data.get("lane_total", data.get("total", 0)),
            )
            data["predicted_density"] = prediction_by_approach.get(approach)
            result[approach] = data
        return result


def _build_sequence_plan(traffic_data):
    """Rank all approaches from one live snapshot and allocate one turn each."""
    config = get_config()
    signal_settings = config["signal"]
    thresholds = config["density_thresholds"]
    _traffic_priority_manager.max_wait_seconds = signal_settings["max_wait_seconds"]

    def green_duration(approach):
        data = traffic_data[approach]
        # The configured density allocations (15/25/40s by default) are the
        # full green phase. Queue size affects approach order, not phase length.
        base = int(signal_settings["green_seconds"].get(
            data.get("density"), signal_settings["min_green_seconds"]
        ))
        return max(
            signal_settings["min_green_seconds"],
            min(base, signal_settings["max_green_seconds"]),
        )

    ordered = []
    scheduled = set()
    measured_demand = {
        approach: {**data, "predicted_density": None}
        for approach, data in traffic_data.items()
    }
    while len(scheduled) < len(APPROACHES):
        selection = _traffic_priority_manager.select_approach(
            measured_demand,
            exclude_approaches=scheduled,
        )
        approach = selection["approach"]
        ordered.append((approach, selection))
        scheduled.add(approach)

    plan = []
    for approach, selection in ordered:
        data = traffic_data[approach]
        plan.append({
            "approach": approach,
            "duration": green_duration(approach),
            "priority_score": selection.get("score"),
            "reason": selection["reason"],
            "demand": dict(data),
        })
    if len(plan) != len(APPROACHES) or {phase["approach"] for phase in plan} != set(APPROACHES):
        raise RuntimeError("A normal signal sequence must contain each approach exactly once.")

    return plan


def _plan_next_normal_turn(current_plan, current_index, build_next_sequence):
    """Use the pending round until complete, then build one fresh round."""
    if current_index + 1 < len(current_plan):
        return current_plan, current_index + 1, False
    return build_next_sequence(), 0, True


def _next_normal_phase(phase):
    transitions = {"green": "yellow", "yellow": "all_red", "all_red": "green"}
    try:
        return transitions[phase]
    except KeyError as err:
        raise ValueError(f"Unknown normal signal phase: {phase}") from err


def _next_phase_fields(plan, active_phase=True, phase_index=0):
    """Expose the same upcoming normal phase to every state consumer."""
    index = phase_index + 1 if active_phase else phase_index
    phase = plan[index] if len(plan) > index else None
    return {
        "next_approach": phase["approach"] if phase else None,
        "next_duration": phase["duration"] if phase else None,
        "next_priority_score": phase.get("priority_score") if phase else None,
        "next_density": phase.get("demand", {}).get("density") if phase else None,
    }


def _green_allocations(plan):
    return {
        phase["approach"]: {
            "duration": phase["duration"],
            "density": phase.get("demand", {}).get("density"),
            "priority_score": phase.get("priority_score"),
        }
        for phase in plan
    }


def _waiting_times_for_plan(
    plan, remaining_seconds, yellow_seconds=0, all_red_seconds=0, current_index=0
):
    waiting_times = {approach: None for approach in APPROACHES}

    if not plan:
        return waiting_times

    if not 0 <= current_index < len(plan):
        return waiting_times
    waiting_times[plan[current_index]["approach"]] = 0
    wait = max(0.0, float(remaining_seconds))

    clearance = max(0.0, float(yellow_seconds)) + max(0.0, float(all_red_seconds))
    for phase in plan[current_index + 1:]:
        wait += clearance
        waiting_times[phase["approach"]] = wait
        wait += phase["duration"]
    # Once the not-yet-served approaches complete this round, show the
    # projected countdown through the same schedule order until the prior
    # approaches receive their next turn. A new live-demand plan replaces
    # these estimates at the actual round boundary.
    for phase in plan[:current_index]:
        wait += clearance
        waiting_times[phase["approach"]] = wait
        wait += phase["duration"]
    return waiting_times


def _waiting_times_for_transition(
    plan, stage, remaining_seconds, yellow_seconds, all_red_seconds, target_index=0
):
    waits = {approach: None for approach in APPROACHES}
    if not 0 <= target_index < len(plan):
        return waits
    wait = max(0.0, float(remaining_seconds))
    clearance = max(0.0, float(yellow_seconds)) + max(0.0, float(all_red_seconds))
    if stage == "yellow":
        wait += all_red_seconds
    for phase in plan[target_index:]:
        waits[phase["approach"]] = round(wait, 2)
        wait += phase["duration"] + clearance
    for phase in plan[:target_index]:
        waits[phase["approach"]] = round(wait, 2)
        wait += phase["duration"] + clearance
    return waits


def _select_emergency_transition(
    current_approach,
    current_phase,
    target_approach,
    current_remaining=0,
    pending_stage=None,
    pending_remaining=None,
    yellow_seconds=3,
):
    """Preserve an in-progress clearance before emergency green is granted."""
    if pending_stage in ("yellow", "all_red"):
        return pending_stage, max(0.0, float(pending_remaining or 0))
    if current_phase in ("yellow", "all_red"):
        return current_phase, max(0.0, float(current_remaining or 0))
    if current_approach and current_approach != target_approach:
        return "yellow", max(0.0, float(yellow_seconds))
    return "green", 0.0


def _emergency_waiting_times(stage, target_approach, remaining_seconds, all_red_seconds):
    waits = {approach: None for approach in APPROACHES}
    target_wait = max(0.0, float(remaining_seconds or 0))
    if stage == "yellow":
        target_wait += max(0.0, float(all_red_seconds))
    waits[target_approach] = round(target_wait, 2)
    return waits


def _emergency_scan_is_stale(last_completed_at, now):
    return (
        last_completed_at is not None
        and float(now) - float(last_completed_at) > EMERGENCY_SCAN_STALE_SECONDS
    )


def _emergency_elapsed_seconds(started_at, now):
    if started_at is None:
        return None
    return max(0.0, float(now) - float(started_at))


def _green_allocation_reason(selection, approach_data, duration):
    demand = approach_data.get(
        "control_count",
        approach_data.get("demand_count", approach_data.get("total", 0)),
    )
    prediction = approach_data.get("predicted_density")
    forecast_note = f" Historical prediction: {prediction}." if prediction else ""
    return (
        f"{selection['reason']} Green allocated {duration}s from "
        f"{demand} smoothed demand vehicles and measured "
        f"{approach_data.get('density', 'Unknown')} density.{forecast_note}"
    )


def _refresh_forecasts(now=None):
    config = get_config()
    now = now or datetime.datetime.now()
    try:
        history = db_operations.get_prediction_history(
            config["prediction"]["history_days"]
        )
        forecasts = predict_next_hours(
            history,
            now,
            config["density_thresholds"],
            config["prediction"]["horizon_hours"],
            config["prediction"]["min_sample_days"],
        )
        with _state_lock:
            STATE["predictions"] = forecasts
            STATE["prediction_error"] = None
        for approach in APPROACHES:
            approach_forecasts = [
                item for item in forecasts
                if item["approach"] == approach
                and item.get("status") == "predicted"
            ]
            expected = next(
                (item for item in approach_forecasts if item.get("expected_congestion")),
                None
            )
            if expected:
                alert_manager.check_predicted_congestion(expected)
            else:
                alert_manager.resolve_predicted_congestion(approach)
    except Exception as err:
        with _state_lock:
            STATE["prediction_error"] = str(err)
        db_operations.insert_system_event(
            "prediction", "Warning", None, str(err)
        )


def _forecast_refresh_worker():
    """Keep historical analytics refreshes off the signal timing loop."""
    while True:
        time.sleep(PREDICTION_REFRESH_SECONDS)
        _refresh_forecasts()


def _traffic_database_logging_worker():
    """Persist periodic measurements without holding the signal scheduler."""
    while True:
        time.sleep(DB_LOG_INTERVAL_SECONDS)
        with _state_lock:
            snapshot = {
                approach: dict(STATE["approaches"][approach])
                for approach in APPROACHES
            }
        for approach, data in snapshot.items():
            try:
                # Periodic occupancy snapshots are distinct from unique passages.
                for vehicle_type, count in data["counts"].items():
                    db_operations.insert_vehicle_count(approach, vehicle_type, count)
                db_operations.insert_traffic_density(
                    approach,
                    data["density"],
                    data.get("density_vehicle_count", data["total"]),
                )
            except Exception as err:
                print(f"[TRAFFIC LOGGING] {approach} database write failed: {err}")


def _emergency_detection_worker():
    """Scan camera snapshots without blocking the signal phase clock."""
    global _emergency_detection_snapshot
    streaks = {approach: 0 for approach in APPROACHES}
    latest_candidates = {}
    while True:
        started = time.monotonic()
        confirmed = {}
        for approach in APPROACHES:
            runtime_data = _runtime[approach]
            with runtime_data["lock"]:
                frame = runtime_data["frame"]
                frame_at = runtime_data.get("camera_last_frame_at")
            if frame_at is None or time.time() - frame_at > 5:
                frame = None
            detection = None
            if frame is not None:
                try:
                    detection = detect_emergency_vehicle(frame, approach)
                except Exception as err:
                    print(f"[EMERGENCY DETECTION] {approach} scan failed: {err}")
            if detection:
                streaks[approach] += 1
                latest_candidates[approach] = detection
            else:
                streaks[approach] = 0
                latest_candidates.pop(approach, None)
            candidate = latest_candidates.get(approach) if streaks[approach] >= 2 else None
            with runtime_data["lock"]:
                runtime_data["emergency_box"] = candidate.get("box") if candidate else None
                runtime_data["emergency_detection"] = dict(candidate) if candidate else None
                runtime_data["emergency_observed_at"] = time.time() if candidate else None
            if candidate:
                confirmed[approach] = candidate

        with _emergency_detection_snapshot_lock:
            _emergency_detection_snapshot = {
                "sequence": _emergency_detection_snapshot["sequence"] + 1,
                "detections": confirmed,
                "completed_at": time.time(),
            }
        time.sleep(max(0.0, 0.5 - (time.monotonic() - started)))


def _control_worker(video_sources):

    global _planned_phases

    phase_clock = SignalPhaseClock()
    last_emergency_scan_sequence = 0
    last_emergency_scan_completed = time.time()
    normal_transition = None
    emergency_transition = None
    normal_resume_plan = None
    normal_resume_index = 0
    normal_round_plan = []
    normal_round_index = 0

    threading.Thread(
        target=_emergency_detection_worker,
        name="emergency-detection-worker",
        daemon=True,
    ).start()

    _refresh_forecasts()
    config = get_config()
    # Let every camera publish a current sample before the first dynamic
    # ranking, so startup uses measured demand from all four approaches.
    # A single empty first frame is not representative traffic demand. Wait
    # for multiple successful samples from each available approach so the
    # first sequence is ranked using its smoothed live measurements.
    required_initial_samples = 3
    first_sample_deadline = time.monotonic() + max(45.0, AI_INTERVAL_SECONDS * 12)
    while time.monotonic() < first_sample_deadline:
        samples_ready = all(
            _runtime[road].get("inference_samples", 0) >= required_initial_samples
            or _runtime[road].get("camera_status") == "error"
            for road in APPROACHES
        )
        if samples_ready:
            break
        time.sleep(0.1)

    if not samples_ready:
        print(
            "[SIGNAL DECISION] startup measurement window elapsed before all "
            "approaches produced three samples; planning from available smoothed data."
        )

    initial_traffic = _get_traffic_snapshot()
    _planned_phases = _build_sequence_plan(initial_traffic)
    normal_round_plan = _planned_phases
    initial_selection = _planned_phases[0]
    initial_approach = initial_selection["approach"]
    initial_data = initial_traffic[initial_approach]
    countdown = initial_selection["duration"]
    phase_clock.start(countdown)
    _traffic_priority_manager.mark_served(initial_approach)
    initial_reason = _green_allocation_reason(
        initial_selection, initial_data, countdown
    )
    with _state_lock:
        STATE["signal"].update({
            "approach": initial_approach,
            "phase": "green",
            "mode": "auto",
            "duration": countdown,
            "remaining": countdown,
            "phase_id": STATE["signal"]["phase_id"] + 1,
            **_next_phase_fields(_planned_phases),
            "green_allocations": _green_allocations(_planned_phases),
            "priority_score": initial_selection.get("score"),
            "decision_reason": initial_reason,
            "waiting_times": _waiting_times_for_plan(
                _planned_phases,
                countdown,
                config["signal"]["yellow_seconds"],
                config["signal"]["all_red_seconds"],
                current_index=normal_round_index,
            ),
            "updated_at": time.time(),
        })
    print(
        f"[SIGNAL DECISION] initial green {initial_approach}: {initial_reason}"
    )

    threading.Thread(
        target=_forecast_refresh_worker,
        name="traffic-forecast-worker",
        daemon=True,
    ).start()
    threading.Thread(
        target=_traffic_database_logging_worker,
        name="traffic-database-logging-worker",
        daemon=True,
    ).start()

    def activate_emergency(detection):

        nonlocal normal_transition, emergency_transition, normal_resume_plan, normal_resume_index

        # Preserve the interrupted normal turn/sequence. Emergency service is
        # an override and must not count as a normal turn or reset the cycle.
        if normal_resume_plan is None:
            if normal_transition:
                normal_resume_plan = [dict(phase) for phase in normal_transition["sequence_plan"]]
                normal_resume_index = normal_transition["target_index"]
            elif STATE["signal"].get("mode") == "auto" and STATE["signal"].get("phase") == "green":
                normal_resume_plan = [dict(phase) for phase in _planned_phases]
                if normal_resume_plan:
                    normal_resume_plan[normal_round_index]["resume_remaining"] = max(
                        0.0, phase_clock.remaining()
                    )
                    normal_resume_index = normal_round_index

        det_id = db_operations.insert_emergency_detection(
            detection["vehicle_type"],
            detection["approach"],
            detection["confidence"]
        )

        alert_manager.raise_emergency_alert(
            detection["vehicle_type"],
            detection["approach"],
            detection["confidence"]
        )

        _emergency_manager.activate_priority(
            detection["approach"],
            detection["vehicle_type"]
        )
        event = _emergency_manager.active_event
        event["started_at_epoch"] = time.time()

        db_operations.insert_signal_timing(
            detection["approach"],
            30,
            "emergency"
        )

        if det_id:

            event_id = db_operations.insert_emergency_priority_event(
                det_id,
                detection["approach"],
                datetime.datetime.now()
            )

            event["db_event_id"] = event_id

        with _state_lock:
            previous_approach = STATE["signal"].get("approach")
            current_phase = STATE["signal"].get("phase", "green")
            transition_remaining = STATE["signal"].get("remaining", 0)

        pending_stage = None
        if emergency_transition:
            pending_stage = emergency_transition["stage"]
            transition_remaining = max(
                0, emergency_transition["deadline"] - time.monotonic()
            )
        elif normal_transition:
            pending_stage = normal_transition["stage"]
            transition_remaining = max(0, countdown)

        stage, transition_remaining = _select_emergency_transition(
            previous_approach,
            current_phase,
            detection["approach"],
            current_remaining=transition_remaining,
            pending_stage=pending_stage,
            pending_remaining=transition_remaining,
            yellow_seconds=get_config()["signal"]["yellow_seconds"],
        )

        normal_transition = None
        if stage == "green":
            emergency_transition = None
            phase_clock.start(0)
        else:
            phase_clock.start(transition_remaining)
            emergency_transition = {
                "stage": stage,
                "target": detection["approach"],
                "from_approach": previous_approach,
                "deadline": time.monotonic() + transition_remaining,
            }

        with _state_lock:

            STATE["signal"]["approach"] = (
                previous_approach if stage == "yellow"
                else detection["approach"] if stage == "green"
                else None
            )
            STATE["signal"]["duration"] = None if stage == "green" else transition_remaining
            STATE["signal"]["remaining"] = (
                None if stage == "green" else transition_remaining
            )
            STATE["signal"]["mode"] = "emergency" if stage == "green" else "transition"
            STATE["signal"]["phase"] = stage
            STATE["signal"]["transition_target"] = detection["approach"]
            STATE["signal"]["waiting_times"] = _emergency_waiting_times(
                stage,
                detection["approach"],
                transition_remaining,
                get_config()["signal"]["all_red_seconds"],
            )
            STATE["signal"]["priority_score"] = None

            STATE["signal"]["decision_reason"] = (
                f"Emergency vehicle priority: "
                f"{detection['vehicle_type']}"
            )
            STATE["signal"]["phase_id"] += 1
            STATE["signal"]["updated_at"] = time.time()

            STATE["emergency"] = {
                "active": True,
                "vehicle_type": detection["vehicle_type"],
                "approach": detection["approach"],
                "confidence": detection["confidence"],
                "event_id": event.get("db_event_id"),
                "started_at": event.get("started_at_epoch"),
                "elapsed_seconds": 0.0,
            }

        print(f"[SIGNAL] Emergency transition toward {detection['approach']} ({stage})")

    def close_emergency_event(switching=False):

        nonlocal emergency_transition

        event = _emergency_manager.clear_priority()

        if not switching:
            emergency_transition = None

        if event:
            alert_manager.resolve_emergency_alert(event["approach"])

        if event and event.get("db_event_id"):

            db_operations.close_emergency_priority_event(
                event["db_event_id"],
                datetime.datetime.now()
            )

        return event

    def resume_pending_normal(current_lane, current_phase):
        nonlocal normal_transition, normal_resume_plan, normal_resume_index
        nonlocal normal_round_index, normal_round_plan
        resume_plan = normal_resume_plan or _build_sequence_plan(_get_traffic_snapshot())
        target_index = normal_resume_index if normal_resume_plan else 0
        normal_resume_plan = None
        normal_resume_index = 0
        target = resume_plan[target_index]
        saved_remaining = target.pop("resume_remaining", None)
        if current_phase == "green" and target["approach"] == current_lane:
            _planned_phases[:] = resume_plan
            normal_round_plan = resume_plan
            normal_round_index = target_index
            countdown = saved_remaining if saved_remaining is not None else target["duration"]
            if saved_remaining is None:
                _traffic_priority_manager.mark_served(target["approach"])
            phase_clock.start(countdown)
            with _state_lock:
                STATE["signal"].update({
                    "approach": target["approach"], "phase": "green", "mode": "auto",
                    "duration": target["duration"], "remaining": countdown,
                    "transition_target": None, "phase_id": STATE["signal"]["phase_id"] + 1,
                    "decision_reason": "Resuming the pending normal green after emergency priority.",
                    **_next_phase_fields(_planned_phases, phase_index=normal_round_index),
                    "green_allocations": _green_allocations(_planned_phases),
                })
        else:
            _planned_phases[:] = resume_plan
            normal_round_plan = resume_plan
            normal_transition = {
                "stage": "yellow", "phase": target,
                "sequence_plan": resume_plan, "target_index": target_index,
                "from_approach": current_lane,
            }
            countdown = get_config()["signal"]["yellow_seconds"]
            phase_clock.start(countdown)
            with _state_lock:
                STATE["signal"].update({
                    "approach": current_lane, "phase": "yellow", "mode": "transition",
                    "duration": countdown, "remaining": countdown,
                    "transition_target": target["approach"],
                    "decision_reason": "Yellow clearance before resuming the pending normal sequence.",
                    **_next_phase_fields(resume_plan, active_phase=False, phase_index=target_index),
                    "green_allocations": _green_allocations(resume_plan),
                })

    while True:

        current_time = time.time()

        # ==========================================
        # 1. DETECT EMERGENCY VEHICLES IN ALL LANES
        # ==========================================

        with _emergency_detection_snapshot_lock:
            scan_snapshot = dict(_emergency_detection_snapshot)
            scan_snapshot["detections"] = dict(_emergency_detection_snapshot["detections"])
        detections = scan_snapshot["detections"]
        new_emergency_scan = scan_snapshot["sequence"] != last_emergency_scan_sequence
        if new_emergency_scan:
            last_emergency_scan_sequence = scan_snapshot["sequence"]
            last_emergency_scan_completed = scan_snapshot["completed_at"] or current_time

        active_event = _emergency_manager.active_event
        detector_stale = active_event is not None and _emergency_scan_is_stale(
            last_emergency_scan_completed, current_time
        )
        if detector_stale:
            detections = {}

        if new_emergency_scan or detector_stale:
            for approach, detection in detections.items():
                print(
                    f"[DETECTION] {approach}: {detection['vehicle_type']} "
                    f"({detection['confidence']:.2f})"
                )

            # ======================================
            # 2. EMERGENCY PRIORITY MANAGEMENT
            # ======================================
            active_event = _emergency_manager.active_event

            if active_event:

                current_emergency_lane = active_event["approach"]

                # Keep current lane green while detected.
                if current_emergency_lane in detections:

                    _emergency_manager.reset_detection_count()

                # Switch immediately if another lane detects
                # an emergency vehicle.
                elif detections:

                    new_detection = detections[
                        next(
                            approach
                            for approach in APPROACHES
                            if approach in detections
                        )
                    ]

                    print(
                        f"[EMERGENCY] Switching priority "
                        f"from {current_emergency_lane} "
                        f"to {new_detection['approach']}"
                    )

                    close_emergency_event(switching=True)

                    activate_emergency(new_detection)

                # Keep priority through brief occlusion, but never let stale
                # camera inference hold an emergency override indefinitely.
                elif detector_stale or _emergency_manager.register_missed_detection():

                    print(
                    "[EMERGENCY] Priority cleared after missed detections. "
                        "Resuming adaptive traffic control."
                    )

                    current_emergency = _emergency_manager.active_event
                    current_lane = current_emergency["approach"] if current_emergency else STATE["signal"].get("approach")
                    current_phase = STATE["signal"].get("phase")
                    close_emergency_event()
                    resume_pending_normal(current_lane, current_phase)

            # Activate a new emergency if no event is active.
            elif detections:

                selected_approach = next(
                    approach
                    for approach in APPROACHES
                    if approach in detections
                )

                activate_emergency(
                    detections[selected_approach]
                )

                countdown = phase_clock.remaining()

        # ==========================================
        # 3. HOLD EMERGENCY GREEN SIGNAL
        # ==========================================

        if _emergency_manager.active_event:

            emergency_lane = (
                _emergency_manager.active_event["approach"]
            )
            transition = emergency_transition
            transition_stage = transition["stage"] if transition else "green"
            now_monotonic = time.monotonic()
            if transition and now_monotonic >= transition["deadline"]:
                if transition_stage == "yellow":
                    all_red = get_config()["signal"]["all_red_seconds"]
                    if all_red > 0:
                        transition["stage"] = "all_red"
                        transition["deadline"] = now_monotonic + all_red
                        transition_stage = "all_red"
                    else:
                        transition_stage = "green"
                elif transition_stage == "all_red":
                    transition_stage = "green"

            if transition and transition_stage == "green":
                emergency_lane = transition["target"]
                emergency_transition = None

            with _state_lock:

                STATE["signal"]["approach"] = (
                    transition.get("from_approach")
                    if transition and transition_stage == "yellow"
                    else None if transition and transition_stage == "all_red"
                    else emergency_lane
                )
                STATE["signal"]["mode"] = (
                    "transition" if transition and transition_stage != "green"
                    else "emergency"
                )
                STATE["signal"]["phase"] = transition_stage
                STATE["signal"]["transition_target"] = (
                    transition["target"] if transition and transition_stage != "green" else None
                )
                if transition and transition_stage != "green":
                    transition_duration = get_config()["signal"][
                        "yellow_seconds" if transition_stage == "yellow" else "all_red_seconds"
                    ]
                    STATE["signal"]["duration"] = transition_duration
                    STATE["signal"]["remaining"] = max(
                        0, round(transition["deadline"] - now_monotonic, 2)
                    )
                else:
                    STATE["signal"]["remaining"] = None
                    STATE["signal"]["duration"] = None
                    if transition:
                        STATE["signal"]["phase_id"] += 1
                transition_remaining = (
                    max(0, transition["deadline"] - now_monotonic)
                    if transition and transition_stage != "green" else 0
                )
                STATE["signal"]["waiting_times"] = _emergency_waiting_times(
                    transition_stage,
                    emergency_lane,
                    transition_remaining,
                    get_config()["signal"]["all_red_seconds"],
                )
                STATE["signal"]["updated_at"] = time.time()
                STATE["signal"]["decision_reason"] = (
                    "Emergency priority active until the vehicle clears."
                )

                STATE["emergency"] = {
                    "active": True,
                    "vehicle_type": (
                        _emergency_manager.active_event["vehicle_type"]
                    ),
                    "approach": emergency_lane,
                    "confidence": STATE["emergency"].get("confidence"),
                    "started_at": _emergency_manager.active_event.get("started_at_epoch"),
                    "elapsed_seconds": round(_emergency_elapsed_seconds(
                        _emergency_manager.active_event.get("started_at_epoch"), current_time
                    ) or 0.0, 1),
                    "event_id": (
                        _emergency_manager.active_event.get("db_event_id")
                    )
                }

            # Do not run the normal countdown while
            # emergency priority is active.
            time.sleep(0.1)
            continue

        # ==========================================
        # 4. NORMAL ADAPTIVE TRAFFIC CONTROL
        # ==========================================

        current_time = time.time()

        # This deadline is set only when a green/clearance phase starts. New
        # detections can affect the next phase, but cannot restart this one.
        countdown = phase_clock.remaining()

        if countdown <= 0:
            config = get_config()
            if normal_transition is None:
                current_approach = STATE["signal"].get("approach")
                sequence_plan, target_index, completed_sequence = _plan_next_normal_turn(
                    normal_round_plan,
                    normal_round_index,
                    lambda: _build_sequence_plan(_get_traffic_snapshot()),
                )
                if completed_sequence:
                    # Demand is sampled once at the boundary. The resulting
                    # full plan is held fixed through all four normal turns.
                    normal_round_plan = sequence_plan
                    _planned_phases[:] = sequence_plan
                    print("[SIGNAL DECISION] complete sequence served; refreshed all approach demands for next sequence.")
                normal_transition = {
                    "stage": _next_normal_phase("green"),
                    "phase": sequence_plan[target_index],
                    "sequence_plan": sequence_plan,
                    "target_index": target_index,
                    "from_approach": current_approach,
                }
                countdown = config["signal"]["yellow_seconds"]
                phase_clock.start(countdown)
                selected = normal_transition["phase"]
                print(
                    f"[SIGNAL DECISION] after clearance, select "
                    f"{selected['approach']}: {selected['reason']}"
                )
                with _state_lock:
                    STATE["signal"].update({
                        "phase": "yellow",
                        "mode": "transition",
                        "transition_target": normal_transition["phase"]["approach"],
                        "duration": countdown,
                        "remaining": countdown,
                        "decision_reason": "Yellow clearance before adaptive phase",
                        **_next_phase_fields(sequence_plan, active_phase=False, phase_index=target_index),
                        "green_allocations": _green_allocations(sequence_plan),
                        "waiting_times": _waiting_times_for_transition(
                            sequence_plan, "yellow", countdown,
                            config["signal"]["yellow_seconds"],
                            config["signal"]["all_red_seconds"], target_index,
                        ),
                        "updated_at": time.time(),
                    })
            elif normal_transition["stage"] == "yellow":
                normal_transition["stage"] = _next_normal_phase(normal_transition["stage"])
                countdown = config["signal"]["all_red_seconds"]
                phase_clock.start(countdown)
                with _state_lock:
                    STATE["signal"].update({
                        "approach": None,
                        "phase": "all_red",
                        "mode": "transition",
                        "duration": countdown,
                        "remaining": countdown,
                        "decision_reason": "All-red clearance before adaptive phase",
                        **_next_phase_fields(
                            normal_transition["sequence_plan"], active_phase=False,
                            phase_index=normal_transition["target_index"],
                        ),
                        "waiting_times": _waiting_times_for_transition(
                            normal_transition["sequence_plan"], "all_red", countdown,
                            config["signal"]["yellow_seconds"],
                            config["signal"]["all_red_seconds"],
                            normal_transition["target_index"],
                        ),
                        "updated_at": time.time(),
                    })
            else:
                next_phase = normal_transition["phase"]
                sequence_plan = normal_transition["sequence_plan"]
                target_index = normal_transition["target_index"]
                normal_transition = None
                countdown = next_phase.pop("resume_remaining", next_phase["duration"])
                phase_clock.start(countdown)
                _traffic_priority_manager.mark_served(next_phase["approach"])
                allocation_reason = _green_allocation_reason(
                    next_phase, next_phase.get("demand", {}), next_phase["duration"]
                )
                print(
                    f"[SIGNAL DECISION] green {next_phase['approach']}: "
                    f"{allocation_reason}"
                )
                _planned_phases[:] = sequence_plan
                normal_round_plan = sequence_plan
                normal_round_index = target_index
                with _state_lock:
                    STATE["signal"].update({
                        "approach": next_phase["approach"],
                        "duration": countdown,
                        "remaining": countdown,
                        "mode": "auto",
                        "phase": "green",
                        "transition_target": None,
                        "phase_id": STATE["signal"]["phase_id"] + 1,
                        "updated_at": time.time(),
                        "priority_score": next_phase["priority_score"],
                        "decision_reason": allocation_reason,
                        **_next_phase_fields(_planned_phases, phase_index=normal_round_index),
                        "green_allocations": _green_allocations(_planned_phases),
                        "waiting_times": _waiting_times_for_plan(
                            _planned_phases, countdown,
                            config["signal"]["yellow_seconds"],
                            config["signal"]["all_red_seconds"], normal_round_index,
                        ),
                    })
                threading.Thread(
                    target=db_operations.insert_signal_timing,
                    args=(next_phase["approach"], countdown, "auto"),
                    daemon=True,
                ).start()

        # ==========================================
        # 5. UPDATE REMAINING TIME
        # ==========================================

        with _state_lock:

            STATE["signal"]["remaining"] = max(
                0.0,
                round(countdown, 2)
            )
            STATE["signal"]["updated_at"] = time.time()
            if normal_transition:
                STATE["signal"]["waiting_times"] = _waiting_times_for_transition(
                    normal_transition["sequence_plan"],
                    normal_transition["stage"],
                    STATE["signal"]["remaining"],
                    get_config()["signal"]["yellow_seconds"],
                    get_config()["signal"]["all_red_seconds"],
                    normal_transition["target_index"],
                )
            else:
                STATE["signal"]["waiting_times"] = _waiting_times_for_plan(
                    _planned_phases,
                    STATE["signal"]["remaining"],
                    get_config()["signal"]["yellow_seconds"],
                    get_config()["signal"]["all_red_seconds"],
                    normal_round_index,
                )

            STATE["emergency"] = {
                "active": False,
                "vehicle_type": None,
                "approach": None,
                "confidence": None,
                "event_id": None,
                "started_at": None,
                "elapsed_seconds": 0.0,
            }

        time.sleep(0.1)
# --------------------------------------------------
# Start engine
# --------------------------------------------------

def start_engine(video_sources=None):

    global _engine_started

    with _engine_start_lock:

        if _engine_started:

            print(
                "[traffic_engine] "
                "Engine already running."
            )

            return

        _engine_started = True

    if video_sources is None:

        video_sources = (
            _resolve_video_sources()
        )

    elif isinstance(
        video_sources,
        str
    ):

        print(
            "[traffic_engine] "
            "Using supplied video as "
            "DEMO feed for all four roads."
        )

        video_sources = {

            approach: {

                "path":
                    video_sources,

                "is_demo_feed":
                    True

            }

            for approach in APPROACHES
        }

    for approach in APPROACHES:
        _runtime[approach]["tracker"].line_y = configured_count_line_for(approach)

    for approach in APPROACHES:

        info = video_sources[
            approach
        ]
        runtime = _runtime[approach]
        with runtime["lock"]:
            runtime["video_info"] = dict(info)

        with _state_lock:

            STATE["approaches"][
                approach
            ][
                "is_demo_feed"
            ] = info[
                "is_demo_feed"
            ]
            STATE["approaches"][approach]["source_label"] = (
                os.path.basename(str(info["path"]))
                if not isinstance(info["path"], int)
                else f"Camera {info['path']}"
            )

        # ------------------------------------------
        # Start camera + AI + frame workers
        # ------------------------------------------

        threading.Thread(
            target=_camera_worker,
            args=(
                approach,
                info
            ),
            daemon=True
        ).start()

        threading.Thread(
            target=_ai_worker,
            args=(
                approach,
                info
            ),
            daemon=True
        ).start()

        threading.Thread(
            target=_frame_worker,
            args=(
                approach,
            ),
            daemon=True
        ).start()



    # ------------------------------------------
    # Start signal/emergency/database worker
    # ------------------------------------------

    threading.Thread(
        target=_control_worker,
        args=(
            video_sources,
        ),
        daemon=True
    ).start()


    print(
        "[traffic_engine] "
        "4-road traffic engine started."
    )


# --------------------------------------------------
# API helpers
# --------------------------------------------------

def get_state_snapshot():

    with _state_lock:

        snapshot_time = time.time()

        return {

            "approaches":
                {
                    approach:
                        dict(
                            STATE[
                                "approaches"
                            ][approach]
                        )
                    for approach
                    in APPROACHES
                },

            "signal":
                dict(
                    STATE["signal"]
                ),

            # Use the same server clock as signal.updated_at so browser
            # countdowns can account for snapshot age without comparing
            # clocks from different machines.
            "server_time": snapshot_time,

            "emergency":
                dict(
                    STATE["emergency"]
                ),
            "predictions": list(STATE["predictions"]),
            "prediction_error": STATE["prediction_error"]

        }


def get_latest_frame():

    with _state_lock:

        return STATE[
            "frame_jpeg"
        ]


def get_road_frame(approach):

    with _state_lock:

        return STATE[
            "frames"
        ].get(
            approach
        )


def get_road_frame_snapshot(approach):
    """Return one road's latest encoded frame and update sequence."""
    with _state_lock:
        return STATE["frames"].get(approach), STATE["frame_versions"].get(approach, 0)


def get_detection_snapshot():
    """Return fresh per-road detector outputs in the fitted 1280x720 space."""
    now = time.time()
    approaches = {}
    for approach in APPROACHES:
        runtime = _runtime[approach]
        with runtime["lock"]:
            observed_at = runtime.get("last_successful_inference_at")
            emergency_at = runtime.get("emergency_observed_at")
            detections = runtime["tracker"].visible_tracks()
            emergency = runtime.get("emergency_detection")
            emergency = (
                {**emergency, "box": list(emergency["box"])}
                if emergency else None
            )
        if observed_at is None or now - observed_at > 1.5:
            detections = []
        if emergency_at is None or now - emergency_at > 1.5:
            emergency = None
        approaches[approach] = {
            "detections": detections,
            "emergency": emergency,
            "observed_at": observed_at,
            "emergency_observed_at": emergency_at,
        }
    return {
        "generated_at": now,
        "frame_size": {"width": 1280, "height": 720},
        "count_line_y": {
            approach: configured_count_line_for(approach)
            for approach in APPROACHES
        },
        "approaches": approaches,
    }


def apply_runtime_config(config):
    """Hot-apply per-camera settings and reopen only cameras whose source changed."""
    resolved_sources = _resolve_video_sources()
    with _state_lock:
        emergency_approach = (
            STATE.get("emergency", {}).get("approach")
            if STATE.get("emergency", {}).get("active") else None
        )
    applied_sources = []
    pending_sources = []
    for approach in APPROACHES:
        camera = config.get("cameras", {}).get(approach, {})
        if "count_line_y" in camera:
            _runtime[approach]["tracker"].line_y = camera["count_line_y"]
        runtime = _runtime[approach]
        next_info = resolved_sources[approach]
        with runtime["lock"]:
            old_info = runtime.get("video_info")
            changed = old_info is not None and (
                old_info.get("path") != next_info.get("path")
                or old_info.get("is_demo_feed") != next_info.get("is_demo_feed")
            )
            if old_info is None or changed:
                if changed and emergency_approach == approach:
                    runtime["pending_video_info"] = dict(next_info)
                    pending_sources.append(approach)
                else:
                    runtime["video_info"] = dict(next_info)
                    runtime["pending_video_info"] = None
                    applied_sources.append(approach)
            if changed:
                if emergency_approach != approach:
                    runtime["source_generation"] = runtime.get("source_generation", 0) + 1
                    runtime["camera_status"] = "reconfiguring"
                    runtime["last_error"] = None
                    runtime["frame"] = None
        if old_info is None or (changed and emergency_approach != approach):
            with _state_lock:
                STATE["frames"][approach] = None
                STATE["approaches"][approach]["is_demo_feed"] = next_info["is_demo_feed"]
                STATE["approaches"][approach]["source_label"] = (
                    os.path.basename(str(next_info["path"]))
                    if not isinstance(next_info["path"], int)
                    else f"Camera {next_info['path']}"
                )
    _refresh_forecasts()
    return {"applied": applied_sources, "pending": pending_sources}


def get_performance_snapshot():
    now = time.time()
    cameras = {}
    with _state_lock:
        demo_flags = {
            approach: STATE["approaches"][approach].get("is_demo_feed", False)
            for approach in APPROACHES
        }
    for approach in APPROACHES:
        runtime = _runtime[approach]
        frame_at = runtime.get("camera_last_frame_at")
        inference_at = runtime.get("last_successful_inference_at")
        frame_age = round(now - frame_at, 1) if frame_at else None
        inference_age = round(now - inference_at, 1) if inference_at else None
        status = runtime.get("camera_status", "starting")
        if status == "online" and (frame_age is None or frame_age > 10):
            status = "stale"
        if runtime.get("last_error") and status == "online":
            status = "degraded"
        cameras[approach] = {
            "status": status,
            "is_demo_feed": demo_flags[approach],
            "frames_received": runtime.get("frames_received", 0),
            "feed_freshness_seconds": frame_age,
            "inference_freshness_seconds": inference_age,
            "detection_fps": round(runtime.get("detection_fps", 0.0), 2),
            "inference_latency_ms": round(runtime["last_inference_seconds"] * 1000, 1)
                if runtime.get("last_inference_seconds") is not None else None,
            "processing_latency_ms": round(runtime["last_processing_seconds"] * 1000, 1)
                if runtime.get("last_processing_seconds") is not None else None,
            "error_count": runtime.get("error_count", 0),
            "last_error": runtime.get("last_error"),
        }
    try:
        import psutil
        memory = {
            "process_rss_mb": round(psutil.Process().memory_info().rss / (1024 * 1024), 2),
            "source": "psutil process RSS",
        }
    except ImportError:
        memory = {"process_rss_mb": None, "source": "unavailable; optional psutil is not installed"}
    return {
        "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "status": (
            "degraded" if any(c["status"] in ("error", "stale", "degraded") for c in cameras.values())
            else "starting" if any(c["status"] in ("starting", "reconnecting") for c in cameras.values())
            else "online"
        ),
        "cameras": cameras,
        "memory": memory,
        "database": db_operations.get_query_performance_snapshot(),
    }


def get_camera_settings():
    config = get_config()
    resolved = _resolve_video_sources()
    settings = {}
    for approach in APPROACHES:
        override = config.get("cameras", {}).get(approach, {})
        settings[approach] = {
            "source": str(override.get("source") or resolved[approach]["path"]),
            "active_source": str((_runtime[approach].get("video_info") or resolved[approach])["path"]),
            "status": _runtime[approach].get("camera_status", "starting"),
            "pending_source": (
                str(_runtime[approach]["pending_video_info"]["path"])
                if _runtime[approach].get("pending_video_info") else None
            ),
            "is_demo_feed": resolved[approach]["is_demo_feed"],
            "count_line_y": configured_count_line_for(approach),
            "lanes": lane_regions_for(approach) or {},
        }
    return settings
