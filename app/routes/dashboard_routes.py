import cv2
import time


from flask import Blueprint, render_template, jsonify, Response

from control import traffic_engine
from db import db_operations
from control.system_config import get_config
from reports.traffic_analytics import get_analytics_snapshot


main_bp = Blueprint("main", __name__)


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

        while True:

            frame = traffic_engine.get_road_frame(
                road_name
            )

            if frame:

                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n"
                    b"Content-Length: "
                    + str(len(frame)).encode()
                    + b"\r\n\r\n"
                    + frame
                    + b"\r\n"
                )

            time.sleep(0.033)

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
