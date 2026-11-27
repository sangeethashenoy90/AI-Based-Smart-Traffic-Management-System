from werkzeug.security import generate_password_hash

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
    monkeypatch.setattr(traffic_engine, "get_camera_settings", lambda: {
        road: {"source": f"{road}.mp4", "count_line_y": 0.72, "lanes": {}, "is_demo_feed": False}
        for road in traffic_engine.APPROACHES
    })
    monkeypatch.setattr(traffic_engine, "apply_runtime_config", lambda config: None)
    monkeypatch.setattr(system_config, "save_config", lambda config: (True, []))
    monkeypatch.setattr(system_config, "get_config", lambda: system_config.DEFAULT_CONFIG)

    with client.session_transaction() as browser_session:
        csrf = browser_session["csrf_token"]
    response = client.post("/api/admin/config", json=system_config.DEFAULT_CONFIG,
                           headers={"X-CSRFToken": csrf})
    assert response.status_code == 200
    assert response.json["saved"] is True

    invalid = {**system_config.DEFAULT_CONFIG,
               "density_thresholds": {"low_max": 10, "medium_max": 2}}
    monkeypatch.setattr(system_config, "save_config", lambda config: (False, ["Invalid thresholds."]))
    response = client.post("/api/admin/config", json=invalid,
                           headers={"X-CSRFToken": csrf})
    assert response.status_code == 400
