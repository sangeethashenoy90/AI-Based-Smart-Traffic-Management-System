from flask import Flask
import os
import secrets


def create_app():

    app = Flask(__name__)
    configured_secret = os.environ.get("FLASK_SECRET_KEY")
    if os.environ.get("APP_ENV", "development").lower() == "production" and not configured_secret:
        raise RuntimeError("FLASK_SECRET_KEY must be configured in production.")
    app.secret_key = configured_secret or secrets.token_hex(32)
    app.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("FLASK_COOKIE_SECURE", "").lower() in ("1", "true", "yes"),
        MAX_CONTENT_LENGTH=64 * 1024,
        TEMPLATES_AUTO_RELOAD=os.environ.get("APP_ENV", "development").lower() != "production",
    )

    from app.routes.dashboard_routes import main_bp
    from app.routes.report_routes import report_bp
    from app.routes.admin_routes import admin_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(report_bp)
    app.register_blueprint(admin_bp)

    print("\n========== FLASK ROUTES ==========")
    print(app.url_map)
    print("==================================\n")

    return app
