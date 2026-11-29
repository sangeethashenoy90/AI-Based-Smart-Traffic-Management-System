"""Database-backed traffic forecasts and observed traffic analytics."""

from collections import defaultdict
from datetime import datetime, timedelta

from db import db_operations

APPROACHES = ("North", "South", "East", "West")


def predict_next_hours(history, now, thresholds, horizon_hours=3, min_sample_days=2):
    """Forecast from real density history, preferring increasingly broad patterns."""
    buckets = defaultdict(list)
    coverage = {approach: {"days": set(), "records": 0} for approach in APPROACHES}
    for row in history:
        approach = row.get("approach")
        day = row.get("sample_day")
        hour = int(row.get("hour", -1))
        if approach not in APPROACHES or day is None or not 0 <= hour <= 23:
            continue
        weekday = int(row.get("weekday", day.weekday()))
        buckets[(approach, weekday, hour)].append(row)
        coverage[approach]["days"].add(day)
        coverage[approach]["records"] += int(row.get("samples", 1) or 0)

    def observed_days(rows):
        return len({row["sample_day"] for row in rows})

    def summarize(rows):
        """Average each day fairly, weighting its grouped rows by real samples."""
        days = defaultdict(lambda: [0.0, 0.0, 0.0])
        for row in rows:
            day = row["sample_day"]
            weight = max(1, int(row.get("samples", 1) or 0))
            bucket = days[day]
            bucket[0] += float(row.get("avg_vehicles") or 0) * weight
            bucket[1] += float(row.get("high_ratio") or 0) * weight
            bucket[2] += weight
        if not days:
            return None, None
        daily = [(values[0] / values[2], values[1] / values[2])
                 for values in days.values()]
        return (sum(item[0] for item in daily) / len(daily),
                sum(item[1] for item in daily) / len(daily))

    predictions = []
    for offset in range(1, horizon_hours + 1):
        target = (now.replace(minute=0, second=0, microsecond=0)
                 + timedelta(hours=offset))
        for approach in APPROACHES:
            weekday_hour_samples = buckets.get((approach, target.weekday(), target.hour), [])
            weekday_hour_days = observed_days(weekday_hour_samples)
            matching_records = sum(int(row.get("samples", 1) or 0)
                                   for row in weekday_hour_samples)
            approach_coverage = coverage[approach]
            common = {
                "sample_days": weekday_hour_days,
                "matching_weekday_hour_days": weekday_hour_days,
                "matching_records": matching_records,
                "required_sample_days": min_sample_days,
                "additional_sample_days": max(0, min_sample_days - weekday_hour_days),
                "available_history_days": len(approach_coverage["days"]),
                "available_history_records": approach_coverage["records"],
                "source": "historical MySQL density samples",
            }
            same_hour_samples = [
                row for row in history
                if row.get("approach") == approach
                and int(row.get("hour", -1)) == target.hour
                and int(row.get("weekday", row["sample_day"].weekday())) != target.weekday()
            ]
            recent_cutoff = now.date() - timedelta(days=6)
            recent_samples = [
                row for row in history
                if row.get("approach") == approach and row.get("sample_day") >= recent_cutoff
            ]

            method = None
            samples = weekday_hour_samples
            confidence = "high"
            warning = None
            if weekday_hour_days >= min_sample_days:
                method = "matching_weekday_hour"
            elif observed_days(same_hour_samples) >= min_sample_days:
                samples = same_hour_samples
                method = "same_hour_other_weekdays"
                confidence = "medium"
                warning = (
                    f"Limited weekday coverage: {weekday_hour_days} matching weekday/hour days; "
                    f"used the same hour across {observed_days(samples)} historical days."
                )
            elif observed_days(recent_samples) >= 1:
                samples = recent_samples
                method = "recent_approach_baseline"
                confidence = "low"
                warning = (
                    "Limited history: no reliable same-hour pattern; used recent records "
                    f"from {observed_days(samples)} day(s) across the last seven calendar days."
                )

            if method is None:
                predictions.append({
                    "approach": approach,
                    "target_at": target.isoformat(timespec="minutes"),
                    "status": "insufficient_data",
                    "predicted_vehicle_count": None,
                    "predicted_density": None,
                    "expected_congestion": None,
                    "forecast_method": "insufficient_history",
                    "confidence": "none",
                    "limited_history_warning": (
                        "No stored matching weekday/hour, same-hour, or recent approach records support a forecast."
                    ),
                    **common,
                })
                continue

            predicted_count, high_ratio = summarize(samples)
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
                "forecast_method": method,
                "confidence": confidence,
                "limited_history_warning": warning,
                "records_used": sum(int(row.get("samples", 1) or 0) for row in samples),
                **common,
                "sample_days": observed_days(samples),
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
    coverage_by_approach = {}
    for approach in APPROACHES:
        approach_rows = [row for row in history if row.get("approach") == approach]
        coverage_by_approach[approach] = {
            "available_days": len({row.get("sample_day") for row in approach_rows
                                   if row.get("sample_day") is not None}),
            "available_records": sum(int(row.get("samples", 1) or 0)
                                      for row in approach_rows),
        }
    upcoming_peaks = sorted(
        (item for item in predictions if item.get("status") == "predicted"),
        key=lambda item: (item["predicted_vehicle_count"], item["target_at"]),
        reverse=True,
    )[:3]
    peak_hours = peak_hour_summary(db_operations.get_peak_hour_data(30))
    trends = {
        period: db_operations.get_traffic_count_trends(period)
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
        "forecast_coverage": {
            "lookback_days": prediction_settings["history_days"],
            "required_matching_days": prediction_settings["min_sample_days"],
            "by_approach": coverage_by_approach,
        },
        "upcoming_peak_periods": upcoming_peaks,
        "peak_hours": peak_hours,
        "trends": trends,
        "trend_source": "average recorded MySQL vehicle-count measurements",
        "prediction_source": "historical MySQL traffic_density samples",
    }
