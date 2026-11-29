import hmac
import os
import secrets
import threading
import time
from collections import defaultdict, deque
from functools import wraps

from flask import Blueprint, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from control import traffic_engine
from control import system_config
from db import db_operations

admin_bp = Blueprint("admin", __name__)
_login_attempt_lock = threading.Lock()
_login_attempts = defaultdict(deque)
LOGIN_LIMIT = 5
LOGIN_WINDOW_SECONDS = 300


def _csrf_token():
    session.setdefault("csrf_token", secrets.token_urlsafe(32))
    return session["csrf_token"]


def _valid_csrf(value):
    expected = session.get("csrf_token", "")
    return bool(expected and value and hmac.compare_digest(expected, value))


def _admin_required(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        if not session.get("admin_id"):
            return jsonify({"error": "Administrator sign-in required."}), 401
        return function(*args, **kwargs)
    return wrapped


def _login_limited(client_key):
    now = time.monotonic()
    with _login_attempt_lock:
        attempts = _login_attempts[client_key]
        while attempts and now - attempts[0] > LOGIN_WINDOW_SECONDS:
            attempts.popleft()
        return len(attempts) >= LOGIN_LIMIT


def _record_login_failure(client_key):
    with _login_attempt_lock:
        _login_attempts[client_key].append(time.monotonic())


@admin_bp.route("/admin", methods=["GET"])
def admin_page():
    return render_template(
        "admin.html",
        authenticated=bool(session.get("admin_id")),
        csrf_token=_csrf_token(),
        error=request.args.get("error"),
    )


@admin_bp.route("/admin/login", methods=["POST"])
def admin_login():
    if not _valid_csrf(request.form.get("csrf_token")):
        return redirect(url_for("admin.admin_page", error="Session expired. Reload and try again."))
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    client_key = request.remote_addr or "unknown"
    if len(username) > 50 or len(password) > 1024 or _login_limited(client_key):
        return redirect(url_for("admin.admin_page", error="Sign-in is temporarily unavailable. Try again later."))
    admin = db_operations.get_admin_by_username(username)
    if not admin or not check_password_hash(admin["password_hash"], password):
        _record_login_failure(client_key)
        return redirect(url_for("admin.admin_page", error="Invalid username or password."))
    with _login_attempt_lock:
        _login_attempts.pop(client_key, None)
    session.clear()
    session["admin_id"] = admin["id"]
    session["admin_username"] = admin["username"]
    _csrf_token()
    return redirect(url_for("admin.admin_page"))


@admin_bp.route("/admin/logout", methods=["POST"])
def admin_logout():
    if not _valid_csrf(request.form.get("csrf_token")):
        return redirect(url_for("admin.admin_page", error="Session expired. Reload and try again."))
    session.clear()
    return redirect(url_for("admin.admin_page"))


@admin_bp.route("/api/admin/config", methods=["GET"])
@_admin_required
def admin_get_config():
    return jsonify({
        "config": system_config.get_config(),
        "effective_cameras": traffic_engine.get_camera_settings(),
        "csrf_token": _csrf_token(),
    })


@admin_bp.route("/api/admin/config", methods=["POST"])
@_admin_required
def admin_save_config():
    if not _valid_csrf(request.headers.get("X-CSRFToken")):
        return jsonify({"error": "Invalid or expired CSRF token."}), 400
    candidate = request.get_json(silent=True)
    previous_cameras = traffic_engine.get_camera_settings()
    normalized, errors = system_config.validate_config(candidate)
    if errors:
        return jsonify({"errors": errors}), 400
    for approach, camera in normalized.get("cameras", {}).items():
        source = camera.get("source", "")
        if source and not source.isdigit() and not os.path.isfile(source):
            return jsonify({"errors": [f"{approach} video file does not exist: {source}"]}), 400
    saved, errors = system_config.save_config(normalized)
    if not saved:
        return jsonify({"errors": errors}), 400
    config = system_config.get_config()
    source_application = traffic_engine.apply_runtime_config(config) or {"applied": [], "pending": []}
    current_cameras = traffic_engine.get_camera_settings()
    source_changed = any(
        previous_cameras[approach]["source"] != current_cameras[approach]["source"]
        or previous_cameras[approach]["is_demo_feed"] != current_cameras[approach]["is_demo_feed"]
        for approach in traffic_engine.APPROACHES
    )
    return jsonify({
        "saved": True,
        "restart_required": False,
        "source_changed": source_changed,
        "message": (
            "Settings saved. Camera sources for the active emergency approach will switch after priority clears."
            if source_application.get("pending") else
            "Settings saved. Updated camera sources are being applied to their individual feeds."
            if source_changed else "Settings saved and applied successfully."
        ),
        "source_application": source_application,
        "config": config,
        "effective_cameras": current_cameras,
    })
