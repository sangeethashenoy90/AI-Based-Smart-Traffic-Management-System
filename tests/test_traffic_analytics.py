from datetime import datetime, date

from db import db_operations
from reports.traffic_analytics import peak_hour_summary, predict_next_hours


def test_predictions_are_historical_and_cover_all_four_approaches():
    now = datetime(2025, 1, 6, 9, 30)  # Monday
    samples = []
    for approach, count in (("North", 12), ("South", 6), ("East", 2), ("West", 9)):
        for sample_day in (date(2024, 12, 23), date(2024, 12, 30)):
            samples.append({
                "approach": approach,
                "sample_day": sample_day,
                "weekday": 0,
                "hour": 10,
                "avg_vehicles": count,
                "high_ratio": 0.75 if approach == "North" else 0.0,
            })

    result = predict_next_hours(
        samples, now, {"low_max": 3, "medium_max": 7},
        horizon_hours=1, min_sample_days=2
    )
    assert {row["approach"] for row in result} == {"North", "South", "East", "West"}
    north = next(row for row in result if row["approach"] == "North")
    assert north["predicted_density"] == "High"
    assert north["expected_congestion"] is True
    assert north["sample_days"] == 2
    assert north["source"] == "historical MySQL density samples"


def test_prediction_is_withheld_without_enough_history():
    result = predict_next_hours(
        [], datetime(2025, 1, 6, 9), {"low_max": 3, "medium_max": 7},
        horizon_hours=1, min_sample_days=2
    )
    assert all(row["status"] == "insufficient_data" for row in result)
    assert all(row["predicted_vehicle_count"] is None for row in result)
    assert all(row["additional_sample_days"] == 2 for row in result)
    assert all(row["available_history_days"] == 0 for row in result)


def test_prediction_reports_matching_and_total_history_per_approach():
    now = datetime(2025, 1, 6, 9)
    history = [
        {"approach": "North", "sample_day": date(2024, 12, day), "weekday": 0,
         "hour": 10, "avg_vehicles": count, "high_ratio": 0, "samples": records}
        for day, count, records in ((23, 4, 6), (30, 8, 7))
    ]
    history.append({
        "approach": "South", "sample_day": date(2024, 12, 24), "weekday": 1,
        "hour": 10, "avg_vehicles": 9, "high_ratio": 1, "samples": 11,
    })
    result = predict_next_hours(
        history, now, {"low_max": 3, "medium_max": 7},
        horizon_hours=1, min_sample_days=2,
    )
    north = next(row for row in result if row["approach"] == "North")
    south = next(row for row in result if row["approach"] == "South")
    assert north["status"] == "predicted"
    assert north["predicted_vehicle_count"] == 6
    assert north["sample_days"] == 2
    assert north["matching_records"] == 13
    assert north["available_history_days"] == 2
    assert north["available_history_records"] == 13
    assert south["status"] == "insufficient_data"
    assert south["sample_days"] == 0
    assert south["additional_sample_days"] == 2
    assert south["available_history_days"] == 1
    assert south["available_history_records"] == 11


def test_forecast_falls_back_to_same_hour_from_other_weekdays():
    now = datetime(2025, 1, 6, 9)
    history = [
        {"approach": "North", "sample_day": date(2025, 1, 1), "weekday": 2,
         "hour": 10, "avg_vehicles": 8, "high_ratio": 0, "samples": 4},
        {"approach": "North", "sample_day": date(2025, 1, 2), "weekday": 3,
         "hour": 10, "avg_vehicles": 12, "high_ratio": 0, "samples": 6},
    ]
    north = next(row for row in predict_next_hours(
        history, now, {"low_max": 3, "medium_max": 7}, horizon_hours=1, min_sample_days=2
    ) if row["approach"] == "North")
    assert north["status"] == "predicted"
    assert north["predicted_vehicle_count"] == 10
    assert north["forecast_method"] == "same_hour_other_weekdays"
    assert north["sample_days"] == 2
    assert north["confidence"] == "medium"
    assert north["limited_history_warning"]


def test_forecast_uses_recent_real_records_as_limited_history_fallback():
    now = datetime(2025, 1, 6, 9)
    history = [{
        "approach": "West", "sample_day": date(2025, 1, 5), "weekday": 6,
        "hour": 18, "avg_vehicles": 5, "high_ratio": 0, "samples": 3,
    }]
    west = next(row for row in predict_next_hours(
        history, now, {"low_max": 3, "medium_max": 7}, horizon_hours=1, min_sample_days=2
    ) if row["approach"] == "West")
    assert west["status"] == "predicted"
    assert west["forecast_method"] == "recent_approach_baseline"
    assert west["predicted_vehicle_count"] == 5
    assert west["sample_days"] == 1
    assert west["confidence"] == "low"
    assert west["limited_history_warning"]


def test_peak_hours_compare_observed_approaches():
    result = peak_hour_summary([
        {"approach": "North", "hour": 8, "avg_passages": 7, "observed_days": 4},
        {"approach": "South", "hour": 8, "avg_passages": 3, "observed_days": 4},
        {"approach": "East", "hour": 17, "avg_passages": 12, "observed_days": 2},
    ])
    assert result[0]["hour"] == 17
    assert result[0]["busiest_approach"] == "East"
    assert result[1]["avg_passages_per_day"] == 10


def test_passage_trends_query_hours_days_and_month_daily(monkeypatch):
    calls = []
    monkeypatch.setattr(db_operations, "_run_query", lambda sql, params, fetch: calls.append((sql, params, fetch)) or [])

    db_operations.get_passage_trends("daily")
    db_operations.get_passage_trends("weekly")
    db_operations.get_passage_trends("monthly")

    daily, weekly, monthly = calls
    assert "DATE_FORMAT(crossed_at, '%Y-%m-%d %H:00')" in daily[0]
    assert "INTERVAL 24 HOUR" in daily[0]
    assert daily[1] == (96,)
    assert "DATE_FORMAT(crossed_at, '%Y-%m-%d')" in weekly[0]
    assert "INTERVAL 6 DAY" in weekly[0]
    assert weekly[1] == (28,)
    assert "DATE_FORMAT(crossed_at, '%Y-%m-%d')" in monthly[0]
    assert "DATE_FORMAT(CURDATE(), '%Y-%m-01')" in monthly[0]
    assert monthly[1] == (124,)


def test_traffic_count_trends_use_recorded_density_samples_for_all_periods(monkeypatch):
    calls = []
    monkeypatch.setattr(
        db_operations, "_run_query",
        lambda sql, params, fetch: calls.append((sql, params, fetch)) or [],
    )

    for period in ("daily", "weekly", "monthly"):
        db_operations.get_traffic_count_trends(period)

    daily, weekly, monthly = calls
    for sql, params, fetch in calls:
        assert "FROM traffic_density" in sql
        assert "AVG(vehicle_count)" in sql
        assert "GROUP BY period, approach" in sql
        assert "vehicle_passages" not in sql
        assert fetch is True
    assert "DATE_FORMAT(recorded_at, '%Y-%m-%d %H:00')" in daily[0]
    assert "INTERVAL 24 HOUR" in daily[0]
    assert daily[1] == (96,)
    assert "DATE_FORMAT(recorded_at, '%Y-%m-%d')" in weekly[0]
    assert "INTERVAL 6 DAY" in weekly[0]
    assert weekly[1] == (28,)
    assert "DATE_FORMAT(CURDATE(), '%Y-%m-01')" in monthly[0]
    assert monthly[1] == (124,)
