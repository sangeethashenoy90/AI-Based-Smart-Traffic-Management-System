from app import create_app
from app.routes import report_routes, dashboard_routes
from control import traffic_engine
from db import db_operations


REPORT_FIXTURE = {
    "report_type": "daily", "start_date": "2025-01-01", "end_date": "2025-01-01",
    "records_available": True,
    "vehicle_totals": [{"vehicle_type": "car", "total": 8}],
    "approach_totals": [{"approach": "North", "total": 8}],
    "density_breakdown": [{"density_level": "High", "occurrences": 2}],
    "emergency_total": 1, "emergency_by_type": [{"vehicle_type": "ambulance", "total": 1}],
    "congestion_total": 1, "signal_replay": {"status": "measured_replay",
        "waiting_time_improvement_percent": 12.5,
        "fixed": {"status": "measured_replay", "average_wait_seconds": 20,
                  "throughput_vehicles_per_hour": 80, "approaches": {}},
        "adaptive": {"status": "measured_replay", "average_wait_seconds": 17.5,
                     "throughput_vehicles_per_hour": 90, "approaches": {}}},
    "data_notes": {"recorded_vehicle_passages": 8},
}


def test_report_json_csv_pdf_and_input_range(monkeypatch):
    monkeypatch.setattr(report_routes, "generate_report", lambda *args: REPORT_FIXTURE)
    app = create_app()
    client = app.test_client()
    json_response = client.get("/api/report?type=daily")
    assert json_response.status_code == 200
    assert json_response.json["records_available"] is True
    csv_response = client.get("/api/report?type=daily&format=csv")
    assert csv_response.mimetype == "text/csv"
    assert "Vehicle type" in csv_response.get_data(as_text=True)
    pdf_response = client.get("/api/report?type=daily&format=pdf")
    assert pdf_response.mimetype == "application/pdf"
    assert pdf_response.data.startswith(b"%PDF-1.4")
    invalid = client.get("/api/report?type=custom&start=2020-01-01&end=2022-01-01")
    assert invalid.status_code == 400


def test_dashboard_monitoring_and_analytics_apis(monkeypatch):
    monkeypatch.setattr(traffic_engine, "get_performance_snapshot", lambda: {
        "status": "online", "cameras": {}, "memory": {"process_rss_mb": 100},
        "database": {"calls": 1, "errors": 0},
    })
    monkeypatch.setattr(db_operations, "get_recent_system_events", lambda limit: [])
    monkeypatch.setattr(traffic_engine, "get_state_snapshot", lambda: {
        "approaches": {road: {"total": 0, "density": "Low"}
                       for road in ("North", "South", "East", "West")}
    })
    monkeypatch.setattr(db_operations, "get_prediction_history", lambda days: [])
    monkeypatch.setattr(db_operations, "get_peak_hour_data", lambda days: [])
    monkeypatch.setattr(db_operations, "get_traffic_count_trends", lambda period: [])
    client = create_app().test_client()
    assert client.get("/api/performance").json["memory"]["process_rss_mb"] == 100
    analytics = client.get("/api/analytics")
    assert analytics.status_code == 200
    assert {item["approach"] for item in analytics.json["current_measurements"]} == {
        "North", "South", "East", "West"
    }
