"""Database-backed traffic forecasts and observed traffic analytics."""

from collections import defaultdict
from datetime import datetime, timedelta

from db import db_operations

APPROACHES = ("North", "South", "East", "West")


def predict_next_hours(history, now, thresholds, horizon_hours=3, min_sample_days=2):
    """Seasonal hour/day-of-week forecast based only on stored MySQL samples."""
    buckets = defaultdict(list)
    for row in history:
        approach = row.get("approach")
        day = row.get("sample_day")
        hour = int(row.get("hour", -1))
        if approach not in APPROACHES or day is None or not 0 <= hour <= 23:
            continue
        weekday = int(row.get("weekday", day.weekday()))
        buckets[(approach, weekday, hour)].append(row)

    predictions = []
    for offset in range(1, horizon_hours + 1):
        target = (now.replace(minute=0, second=0, microsecond=0)
                 + timedelta(hours=offset))
        for approach in APPROACHES:
            samples = buckets.get((approach, target.weekday(), target.hour), [])
            sample_days = len({row.get("sample_day") for row in samples})
            if sample_days < min_sample_days:
                predictions.append({
                    "approach": approach,
                    "target_at": target.isoformat(timespec="minutes"),
                    "status": "insufficient_data",
                    "predicted_vehicle_count": None,
                    "predicted_density": None,
                    "expected_congestion": None,
                    "sample_days": sample_days,
                    "source": "historical MySQL density samples",
                })
                continue
            predicted_count = sum(float(row.get("avg_vehicles") or 0) for row in samples) / sample_days
            high_ratio = sum(float(row.get("high_ratio") or 0) for row in samples) / sample_days
            if predicted_count <= thresholds["low_max"] and high_ratio < 0.5:
                density = "Low"
            elif predicted_count <= thresholds["medium_max"] and high_ratio < 0.5:
                density = "Medium"
            else:
                density = "High"
            predictions.append({
                "approach": approach,
                "target_at": target.isoformat(timespec="minutes"),
                "status": "predicted",
                "predicted_vehicle_count": round(predicted_count, 2),
                "predicted_density": density,
                "expected_congestion": density == "High",
                "sample_days": sample_days,
                "source": "historical MySQL density samples",
            })
    return predictions


def peak_hour_summary(rows):
    by_hour = defaultdict(lambda: {"total": 0.0, "days": 0, "roads": defaultdict(float)})
    for row in rows:
        hour = int(row["hour"])
        bucket = by_hour[hour]
        bucket["total"] += float(row.get("avg_passages") or 0)
        bucket["days"] = max(bucket["days"], int(row.get("observed_days") or 0))
        bucket["roads"][row["approach"]] += float(row.get("avg_passages") or 0)
    result = []
    for hour, values in by_hour.items():
        leader = max(values["roads"], key=values["roads"].get)
        result.append({
            "hour": hour,
            "label": f"{hour:02d}:00–{(hour + 1) % 24:02d}:00",
            "avg_passages_per_day": round(values["total"], 2),
            "busiest_approach": leader,
            "observed_days": values["days"],
        })
    return sorted(result, key=lambda item: item["avg_passages_per_day"], reverse=True)[:5]


def get_analytics_snapshot(live_approaches, config, now=None):
    now = now or datetime.now()
    prediction_settings = config["prediction"]
    history = db_operations.get_prediction_history(prediction_settings["history_days"])
    predictions = predict_next_hours(
        history,
        now,
        config["density_thresholds"],
        prediction_settings["horizon_hours"],
        prediction_settings["min_sample_days"],
    )
    peak_hours = peak_hour_summary(db_operations.get_peak_hour_data(30))
    trends = {
        period: db_operations.get_passage_trends(period)
        for period in ("daily", "weekly", "monthly")
    }
    live = [
        {"approach": approach, "visible_vehicles": int(data.get("total", 0)),
         "density": data.get("density", "Low"), "source": "current camera detections"}
        for approach, data in live_approaches.items()
    ]
    busiest = max(live, key=lambda item: item["visible_vehicles"], default=None)
    return {
        "generated_at": now.isoformat(timespec="seconds"),
        "current_measurements": live,
        "busiest_approach": busiest,
        "predictions": predictions,
        "peak_hours": peak_hours,
        "trends": trends,
        "trend_source": "tracked MySQL vehicle passages",
        "prediction_source": "historical MySQL traffic_density samples",
    }
