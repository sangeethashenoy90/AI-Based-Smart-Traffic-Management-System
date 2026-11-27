from app import create_app
from app.routes import admin_routes


def test_app_session_cookie_security_defaults():
    app = create_app()
    assert app.config["SESSION_COOKIE_HTTPONLY"] is True
    assert app.config["SESSION_COOKIE_SAMESITE"] == "Lax"
    assert app.config["MAX_CONTENT_LENGTH"] == 64 * 1024


def test_admin_login_rate_limits_failures_and_keeps_api_protected(monkeypatch):
    app = create_app()
    app.testing = True
    client = app.test_client()
    monkeypatch.setattr(admin_routes.db_operations, "get_admin_by_username", lambda username: None)
    client.get("/admin")
    with client.session_transaction() as sess:
        csrf = sess["csrf_token"]
    for _ in range(admin_routes.LOGIN_LIMIT):
        client.post("/admin/login", data={"csrf_token": csrf, "username": "unknown", "password": "bad"},
                    environ_base={"REMOTE_ADDR": "192.0.2.55"})
    assert admin_routes._login_limited("192.0.2.55")
    assert client.get("/api/admin/config").status_code == 401
