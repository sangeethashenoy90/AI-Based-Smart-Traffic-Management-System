from werkzeug.security import generate_password_hash
from copy import deepcopy

from app import create_app
from app.routes import admin_routes
from control import traffic_engine
from control import system_config


def test_admin_config_requires_authenticated_session():
    app = create_app()
    app.testing = True
    client = app.test_client()
    response = client.get("/api/admin/config")
    assert response.status_code == 401


def test_admin_login_and_validated_config_save(monkeypatch):
    app = create_app()
    app.testing = True
    client = app.test_client()
    account = {
        "id": 7,
        "username": "traffic-admin",
        "password_hash": generate_password_hash("valid-test-password"),
    }
    monkeypatch.setattr(admin_routes.db_operations, "get_admin_by_username", lambda username: account)
    response = client.get("/admin")
    assert response.status_code == 200
    with client.session_transaction() as browser_session:
        token = browser_session["csrf_token"]
    client.post("/admin/login", data={
        "csrf_token": token,
        "username": "traffic-admin",
        "password": "valid-test-password",
    })
    desired = deepcopy(system_config.DEFAULT_CONFIG)
    desired["cameras"] = {
        "North": {"source": "data/emergency_videos/ambulance1.mp4", "count_line_y": 0.72, "lanes": {}},
        "South": {"source": "data/traffic_videos/traffic1.mp4", "count_line_y": 0.72, "lanes": {}},
        "East": {"source": "data/traffic_videos/traffic2.mp4", "count_line_y": 0.72, "lanes": {}},
        "West": {"source": "data/traffic_videos/traffic4.mp4", "count_line_y": 0.72, "lanes": {}},
    }
    old_cameras = {
        road: {"source": f"old-{road}.mp4", "count_line_y": 0.72, "lanes": {}, "is_demo_feed": False}
        for road in traffic_engine.APPROACHES
    }
    new_cameras = {
        road: {"source": value["source"], "count_line_y": 0.72, "lanes": {}, "is_demo_feed": False}
        for road, value in desired["cameras"].items()
    }
    camera_reads = {"count": 0}
    def camera_settings():
        camera_reads["count"] += 1
        return old_cameras if camera_reads["count"] == 1 else new_cameras

    monkeypatch.setattr(traffic_engine, "get_camera_settings", camera_settings)
    monkeypatch.setattr(traffic_engine, "apply_runtime_config", lambda config: None)
    monkeypatch.setattr(system_config, "save_config", lambda config: (True, []))
    monkeypatch.setattr(system_config, "get_config", lambda: desired)

    with client.session_transaction() as browser_session:
        csrf = browser_session["csrf_token"]
    response = client.post("/api/admin/config", json=desired,
                           headers={"X-CSRFToken": csrf})
    assert response.status_code == 200
    assert response.json["saved"] is True
    assert response.json["source_changed"] is True
    assert response.json["restart_required"] is False
    assert response.json["effective_cameras"]["North"]["source"] == desired["cameras"]["North"]["source"]

    invalid = {**system_config.DEFAULT_CONFIG,
               "density_thresholds": {"low_max": 10, "medium_max": 2}}
    monkeypatch.setattr(system_config, "save_config", lambda config: (False, ["Invalid thresholds."]))
    response = client.post("/api/admin/config", json=invalid,
                           headers={"X-CSRFToken": csrf})
    assert response.status_code == 400
