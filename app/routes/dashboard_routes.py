import cv2
import time
import mimetypes
from pathlib import Path


from flask import Blueprint, render_template, jsonify, Response, abort, send_file

from control import traffic_engine
from db import db_operations
from control.system_config import get_config
from reports.traffic_analytics import get_analytics_snapshot


main_bp = Blueprint("main", __name__)
_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_DATA_ROOT = _PROJECT_ROOT / "data"


@main_bp.route("/")
def dashboard():
    return render_template("dashboard.html")


@main_bp.route("/signal-status")
def signal_status():
    return render_template("signal_status.html")


@main_bp.route("/alerts")
def alerts_page():
    return render_template("alerts.html")


@main_bp.route("/api/state")
def api_state():
    return jsonify(
        traffic_engine.get_state_snapshot()
    )


@main_bp.route("/api/detections")
def api_detections():
    return jsonify(traffic_engine.get_detection_snapshot())


@main_bp.route("/video_source/<road>")
def video_source(road):
    """Serve the configured MP4 with browser range support for native playback."""
    if road not in traffic_engine.APPROACHES:
        abort(404)
    camera = traffic_engine.get_camera_settings().get(road, {})
    source = camera.get("active_source") or camera.get("source")
    if not source or str(source).isdigit():
        abort(404)
    path = Path(source)
    if not path.is_absolute():
        path = _PROJECT_ROOT / path
    try:
        resolved = path.resolve(strict=True)
        resolved.relative_to(_DATA_ROOT.resolve())
    except (OSError, ValueError):
        abort(404)
    if not resolved.is_file() or resolved.suffix.lower() not in {".mp4", ".m4v", ".mov"}:
        abort(404)
    response = send_file(
        resolved,
        mimetype=mimetypes.guess_type(resolved.name)[0] or "video/mp4",
        conditional=True,
        max_age=0,
    )
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response


@main_bp.route("/api/analytics")
def api_analytics():
    state = traffic_engine.get_state_snapshot()
    return jsonify(get_analytics_snapshot(state["approaches"], get_config()))


@main_bp.route("/api/performance")
def api_performance():
    events = db_operations.get_recent_system_events(20)
    return jsonify({
        **traffic_engine.get_performance_snapshot(),
        "recent_errors": events,
    })


@main_bp.route("/api/alerts/<alert_type>")
def api_alerts(alert_type):

    rows = db_operations.get_recent_alerts(
        alert_type=None if alert_type == "all" else alert_type,
        limit=15
    )

    for row in rows:
        if row.get("created_at"):
            row["created_at"] = (
                row["created_at"]
                .strftime("%Y-%m-%d %H:%M:%S")
            )

    return jsonify(rows)


def _generate_mjpeg():

    while True:

        frame = traffic_engine.get_latest_frame()

        if frame:

            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n\r\n"
                + frame
                + b"\r\n"
            )

        time.sleep(0.04)

@main_bp.route("/video_feed/<road>")
def video_feed_road(road):

    def _generate(road_name):
        last_version = -1
        while True:
            frame, version = traffic_engine.get_road_frame_snapshot(road_name)
            if frame and version != last_version:
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n"
                    b"Content-Length: "
                    + str(len(frame)).encode()
                    + b"\r\n\r\n"
                    + frame
                    + b"\r\n"
                )
                last_version = version
            else:
                time.sleep(0.01)

    return Response(
        _generate(road),
        mimetype=(
            "multipart/x-mixed-replace; "
            "boundary=frame"
        )
    )

@main_bp.route("/video_test")
def video_test():

    def generate():

        cap = cv2.VideoCapture(
            "data/emergency_videos/ambulance1.mp4"
        )

        fps = cap.get(cv2.CAP_PROP_FPS)

        if fps <= 0:
            fps = 30.0

        frame_interval = 1.0 / fps

        while True:

            start = time.perf_counter()

            ret, frame = cap.read()

            if not ret:

                cap.set(
                    cv2.CAP_PROP_POS_FRAMES,
                    0
                )

                continue

            frame = cv2.resize(
                frame,
                (1280, 720)
            )

            ok, buffer = cv2.imencode(
                ".jpg",
                frame,
                [
                    cv2.IMWRITE_JPEG_QUALITY,
                    75
                ]
            )

            if ok:

                data = buffer.tobytes()

                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n"
                    b"Content-Length: "
                    + str(len(data)).encode()
                    + b"\r\n\r\n"
                    + data
                    + b"\r\n"
                )

            elapsed = (
                time.perf_counter() - start
            )

            sleep_time = (
                frame_interval - elapsed
            )

            if sleep_time > 0:
                time.sleep(sleep_time)

        cap.release()

    return Response(
        generate(),
        mimetype=(
            "multipart/x-mixed-replace; "
            "boundary=frame"
        )
    )
