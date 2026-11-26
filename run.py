from app import create_app
from control import traffic_engine


app = create_app()


if __name__ == "__main__":

    traffic_engine.start_engine()

    app.run(
        debug=False,
        use_reloader=False,
        threaded=True
    )