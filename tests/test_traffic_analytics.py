from datetime import datetime, date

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


def test_peak_hours_compare_observed_approaches():
    result = peak_hour_summary([
        {"approach": "North", "hour": 8, "avg_passages": 7, "observed_days": 4},
        {"approach": "South", "hour": 8, "avg_passages": 3, "observed_days": 4},
        {"approach": "East", "hour": 17, "avg_passages": 12, "observed_days": 2},
    ])
    assert result[0]["hour"] == 17
    assert result[0]["busiest_approach"] == "East"
    assert result[1]["avg_passages_per_day"] == 10
