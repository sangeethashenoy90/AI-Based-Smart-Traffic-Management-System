import os
import threading
import time
import datetime
import cv2

from ai.video_capture import open_video_source
from ai.detector import detect_vehicles
from ai.classifier_counter import count_vehicle_types
from ai.density_calculator import calculate_density
from ai.emergency_detector import (
    detect_emergency_vehicle,
)

from control.signal_controller import SignalController
from control.emergency_priority import EmergencyPriorityManager
from control.traffic_priority import TrafficPriorityManager

from alerts import alert_manager
from db import db_operations


APPROACHES = [
    "North",
    "South",
    "East",
    "West",
]

DB_LOG_INTERVAL_SECONDS = 5

VIDEO_SOURCE_CONFIG = {
    "North": "data/emergency_videos/ambulance1.mp4",
    "South": "data/traffic_videos/traffic1.mp4",
    "East": "data/traffic_videos/traffic2.mp4",
    "West": "data/emergency_videos/fire1.mp4",
}

FALLBACK_DEMO_VIDEO = (
    "data/traffic_videos/traffic1.mp4"
)

# YOLO processing interval.
# Each road is processed periodically while
# camera playback continues independently.
AI_INTERVAL_SECONDS = 3.0


def _resolve_video_sources():

    resolved = {}

    for approach, path in VIDEO_SOURCE_CONFIG.items():

        if os.path.exists(path):

            resolved[approach] = {
                "path": path,
                "is_demo_feed": False
            }

        else:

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

            "is_demo_feed": True

        }

        for approach in APPROACHES
    },

    "signal": {
        "approach": "North",
        "duration": 15,
        "mode": "auto",
        "remaining": 15,
        "priority_score": None,
        "decision_reason": "System initialized"
    },

    "emergency": {

        "active": False,

        "vehicle_type": None,

        "approach": None

    },

    "frame_jpeg": None,

    "frames": {

        approach: None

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

        "last_ai_time": 0,

        "lock": threading.Lock(),

        "running": True

    }

    for approach in APPROACHES

}

_engine_started = False

_engine_start_lock = threading.Lock()


# --------------------------------------------------
# Overlay
# --------------------------------------------------

def _draw_overlay(
    frame,
    detections,
    approach_name,
    snapshot,
    emergency_box=None
):

    for det in detections:

        x1, y1, x2, y2 = det["box"]

        label = (
            f'{det["class"]} '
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

    if signal["approach"] == approach_name:

        signal_text = (
            f'Signal: GREEN - '
            f'{max(0, signal["remaining"])}s '
            f'({signal["mode"]})'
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

    print(
        f"[CAMERA START] "
        f"approach={approach} "
        f"video={video_info['path']} "
        f"thread={threading.current_thread().name}"
    )

    cap = open_video_source(
        video_info["path"]
    )

    video_fps = cap.get(
        cv2.CAP_PROP_FPS
    )

    if video_fps <= 0:
        video_fps = 30.0

    frame_interval = 1.0 / video_fps

    # Playback frame counter
    playback_frame_count = 0

    # Diagnostic counter
    test_frame_count = 0
    test_start = time.perf_counter()

    # Absolute playback clock
    playback_start = time.perf_counter()

    while _runtime[approach]["running"]:

        ret, frame = cap.read()

        if not ret:

            cap.set(
                cv2.CAP_PROP_POS_FRAMES,
                0
            )

            # Restart playback timing
            playback_start = time.perf_counter()
            playback_frame_count = 0

            continue

        frame = cv2.resize(
            frame,
            (1280, 720)
        )

        playback_frame_count += 1
        test_frame_count += 1

        with _runtime[approach]["lock"]:

            _runtime[approach]["frame"] = (
                frame.copy()
            )

        # ------------------------------------------
        # Camera FPS diagnostic
        # ------------------------------------------

        if test_frame_count == 300:

            test_elapsed = (
                time.perf_counter()
                - test_start
            )

            print(
                f"[CAMERA TEST] "
                f"{test_frame_count} frames in "
                f"{test_elapsed:.2f}s "
                f"({test_frame_count / test_elapsed:.2f} FPS)"
            )

            test_frame_count = 0
            test_start = time.perf_counter()

        # ------------------------------------------
        # Maintain original video playback speed
        # ------------------------------------------

        target_time = (
            playback_start
            + (
                playback_frame_count
                * frame_interval
            )
        )

        sleep_time = (
            target_time
            - time.perf_counter()
        )

        if sleep_time > 0:

            time.sleep(
                sleep_time
            )

    cap.release()
# --------------------------------------------------
# AI worker
# --------------------------------------------------

def _ai_worker(
    approach,
    video_info
):

    while _runtime[approach]["running"]:

        start_time = time.time()

        with _runtime[approach]["lock"]:

            frame = _runtime[approach]["frame"]

            if frame is not None:

                frame_for_ai = frame.copy()

            else:

                frame_for_ai = None


        if frame_for_ai is not None:

            try:

                detections = detect_vehicles(
                    frame_for_ai
                )

                type_counts = (
                    count_vehicle_types(
                        detections
                    )
                )

                density, total = (
                    calculate_density(
                        type_counts
                    )
                )

                with _runtime[approach]["lock"]:

                    _runtime[approach][
                        "detections"
                    ] = detections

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

                        "is_demo_feed":
                            video_info[
                                "is_demo_feed"
                            ]

                    }


                alert_manager.check_congestion(
                    approach,
                    density,
                    total
                )

            except Exception as err:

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

    frame_worker_count = 0
    frame_worker_start = time.perf_counter()
    last_frame_id = -1
    unique_frames_received = 0

    while _runtime[approach]["running"]:

        with _runtime[approach]["lock"]:

            frame = _runtime[approach]["frame"]

            frame_id = _runtime[approach].get(
                "frame_id",
                -1
            )

            detections = list(
                _runtime[approach][
                    "detections"
                ]
            )

            emergency_box = _runtime[approach].get(
                "emergency_box"
)

            if frame is not None:

                output_frame = frame.copy()

            else:

                output_frame = None


        if output_frame is not None:

            with _state_lock:

                snapshot = {

                    "approaches":
                        dict(
                            STATE[
                                "approaches"
                            ]
                        ),

                    "signal":
                        dict(
                            STATE["signal"]
                        ),

                    "emergency":
                        dict(
                            STATE["emergency"]
                        )

                }


            _draw_overlay(
                output_frame,
                detections,
                approach,
                snapshot,
                emergency_box
            )


            ok, buffer = cv2.imencode(
                ".jpg",
                output_frame,
                [
                    cv2.IMWRITE_JPEG_QUALITY,
                    75
                ]
            )

            if ok:

                with _state_lock:

                    STATE["frames"][
                        approach
                    ] = buffer.tobytes()

            frame_worker_count += 1

            if frame_worker_count == 300:

                elapsed = (
                    time.perf_counter()
                    - frame_worker_start
                )

                print(
                    f"[FRAME TEST] "
                    f"{frame_worker_count} frames in "
                    f"{elapsed:.2f}s "
                    f"({frame_worker_count / elapsed:.2f} FPS)"
                )

                frame_worker_count = 0
                frame_worker_start = time.perf_counter()
            


        # Small delay prevents unnecessary CPU usage
        time.sleep(0.03)


# --------------------------------------------------
# Signal + emergency engine
# --------------------------------------------------

def _control_worker(video_sources):

    last_db_log = time.time()
    last_signal_update = time.time()
    last_emergency_check = 0

    countdown = _signal_controller.calculate_green_duration("Low")

    def activate_emergency(detection):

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

        if det_id:

            event_id = db_operations.insert_emergency_priority_event(
                det_id,
                detection["approach"],
                datetime.datetime.now()
            )

            event["db_event_id"] = event_id

        with _state_lock:

            STATE["signal"]["approach"] = detection["approach"]
            STATE["signal"]["duration"] = 30
            STATE["signal"]["remaining"] = 30
            STATE["signal"]["mode"] = "manual"
            STATE["signal"]["priority_score"] = None

            STATE["signal"]["decision_reason"] = (
                f"Emergency vehicle priority: "
                f"{detection['vehicle_type']}"
            )

            STATE["emergency"] = {
                "active": True,
                "vehicle_type": detection["vehicle_type"],
                "approach": detection["approach"],
                "event_id": event.get("db_event_id")
            }

        print(
            f"[SIGNAL] GREEN for {detection['approach']}"
        )

    def close_emergency_event():

        event = _emergency_manager.clear_priority()

        if event and event.get("db_event_id"):

            db_operations.close_emergency_priority_event(
                event["db_event_id"],
                datetime.datetime.now()
            )

        return event

    while True:

        current_time = time.time()

        # ==========================================
        # 1. DETECT EMERGENCY VEHICLES IN ALL LANES
        # ==========================================

        detections = {}

        if current_time - last_emergency_check >= 0.5:

            last_emergency_check = current_time

            for approach in APPROACHES:

                runtime_data = _runtime[approach]

                with runtime_data["lock"]:
                    frame = runtime_data["frame"]

                detection = None

                if frame is not None:

                    detection = detect_emergency_vehicle(
                        frame,
                        approach
                    )

                with runtime_data["lock"]:

                    runtime_data["emergency_box"] = (
                        detection.get("box")
                        if detection else None
                    )

                if detection:

                    detections[approach] = detection

                    print(
                        f"[DETECTION] {approach}: "
                        f"{detection['vehicle_type']} "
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

                    close_emergency_event()

                    activate_emergency(new_detection)

                    countdown = 30
                    last_signal_update = time.time()

                # No emergency vehicle detected in any lane.
                else:

                    print(
                        "[EMERGENCY] Vehicle no longer detected. "
                        "Resuming adaptive traffic control."
                    )

                    close_emergency_event()

                    countdown = 0
                    last_signal_update = time.time()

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

                countdown = 30
                last_signal_update = time.time()

        # ==========================================
        # 3. HOLD EMERGENCY GREEN SIGNAL
        # ==========================================

        if _emergency_manager.active_event:

            emergency_lane = (
                _emergency_manager.active_event["approach"]
            )

            with _state_lock:

                STATE["signal"]["approach"] = emergency_lane
                STATE["signal"]["mode"] = "manual"
                STATE["signal"]["remaining"] = 30
                STATE["signal"]["duration"] = 30
                STATE["signal"]["decision_reason"] = (
                    "Emergency priority active - GREEN held"
                )

                STATE["emergency"] = {
                    "active": True,
                    "vehicle_type": (
                        _emergency_manager.active_event["vehicle_type"]
                    ),
                    "approach": emergency_lane,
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

        elapsed = current_time - last_signal_update

        if elapsed >= 1:

            seconds_passed = int(elapsed)

            countdown -= seconds_passed

            last_signal_update = current_time

        if countdown <= 0:

            current_approach = STATE["signal"]["approach"]

            with _state_lock:

                traffic_data = {
                    approach: dict(
                        STATE["approaches"][approach]
                    )
                    for approach in APPROACHES
                }

            priority_result = (
                _traffic_priority_manager.select_approach(
                    traffic_data,
                    exclude_approach=current_approach
                )
            )

            next_approach = priority_result["approach"]

            decision_reason = priority_result["reason"]
            priority_score = priority_result["score"]

            level = traffic_data[next_approach]["density"]

            decision = _signal_controller.decide_signal(
                next_approach,
                level
            )

            countdown = decision["duration"]
            last_signal_update = time.time()

            _traffic_priority_manager.mark_served(
                decision["approach"]
            )

            with _state_lock:

                STATE["signal"]["approach"] = decision["approach"]
                STATE["signal"]["duration"] = decision["duration"]
                STATE["signal"]["remaining"] = countdown
                STATE["signal"]["mode"] = "auto"

                STATE["signal"]["priority_score"] = priority_score
                STATE["signal"]["decision_reason"] = decision_reason

            db_operations.insert_signal_timing(
                decision["approach"],
                decision["duration"],
                "auto"
            )

        # ==========================================
        # 5. UPDATE REMAINING TIME
        # ==========================================

        with _state_lock:

            STATE["signal"]["remaining"] = max(
                0,
                int(countdown)
            )

            STATE["emergency"] = {
                "active": False,
                "vehicle_type": None,
                "approach": None,
                "event_id": None
            }

        # ==========================================
        # 6. DATABASE LOGGING
        # ==========================================

        if current_time - last_db_log >= DB_LOG_INTERVAL_SECONDS:

            with _state_lock:

                database_snapshot = {
                    approach: dict(
                        STATE["approaches"][approach]
                    )
                    for approach in APPROACHES
                }

            for approach, data in database_snapshot.items():

                for vehicle_type, count in data["counts"].items():

                    db_operations.insert_vehicle_count(
                        approach,
                        vehicle_type,
                        count
                    )

                db_operations.insert_traffic_density(
                    approach,
                    data["density"],
                    data["total"]
                )

            last_db_log = current_time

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

        info = video_sources[
            approach
        ]

        with _state_lock:

            STATE["approaches"][
                approach
            ][
                "is_demo_feed"
            ] = info[
                "is_demo_feed"
            ]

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

            "emergency":
                dict(
                    STATE["emergency"]
                )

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