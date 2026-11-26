from flask import Flask


def create_app():

    app = Flask(__name__)

    from app.routes.dashboard_routes import main_bp
    from app.routes.report_routes import report_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(report_bp)

    print("\n========== FLASK ROUTES ==========")
    print(app.url_map)
    print("==================================\n")

    return app