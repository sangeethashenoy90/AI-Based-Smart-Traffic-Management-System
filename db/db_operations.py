"""MySQL persistence and query helpers used by the traffic application."""

import json
import os
import threading
import time
from decimal import Decimal

import mysql.connector
from dotenv import load_dotenv

load_dotenv()

_query_stats_lock = threading.Lock()
_query_stats = {
    "calls": 0,
    "errors": 0,
    "total_seconds": 0.0,
    "max_seconds": 0.0,
    "last_seconds": None,
}


def get_query_performance_snapshot(since=None):
    """Return aggregate query timings, optionally relative to a prior snapshot."""
    with _query_stats_lock:
        current = dict(_query_stats)
    if since is None:
        return current
    return {
        key: (current[key] - since.get(key, 0)
              if key in ("calls", "errors", "total_seconds") else current[key])
        for key in current
    }


def _record_query_metric(started, failed=False):
    elapsed = time.perf_counter() - started
    with _query_stats_lock:
        _query_stats["calls"] += 1
        _query_stats["errors"] += int(failed)
        _query_stats["total_seconds"] += elapsed
        _query_stats["max_seconds"] = max(_query_stats["max_seconds"], elapsed)
        _query_stats["last_seconds"] = elapsed


def get_connection():
    return mysql.connector.connect(
        host=os.environ.get("DB_HOST"),
        user=os.environ.get("DB_USER"),
        password=os.environ.get("DB_PASSWORD"),
        database=os.environ.get("DB_NAME"),
    )


def _run_query(query, params=None, fetch=False, commit=False):
    """Run one query and reliably release its cursor and connection."""
    started = time.perf_counter()
    failed = False
    conn = cursor = None
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(query, params or ())
        result = cursor.fetchall() if fetch else None
        if commit:
            conn.commit()
            result = cursor.lastrowid
        return result
    except mysql.connector.Error as err:
        failed = True
        if conn is not None:
            try:
                conn.rollback()
            except mysql.connector.Error:
                pass
        print(f"[DB ERROR] {err} - continuing without database write.")
        return None
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()
        _record_query_metric(started, failed)


def insert_vehicle_count(approach, vehicle_type, count):
    return _run_query(
        "INSERT INTO vehicle_counts (approach, vehicle_type, count) VALUES (%s, %s, %s)",
        (approach, vehicle_type, count), commit=True,
    )


def insert_vehicle_passage(approach, vehicle_type, track_id=None):
    return _run_query(
        "INSERT INTO vehicle_passages (approach, vehicle_type, track_id) VALUES (%s, %s, %s)",
        (approach, vehicle_type, track_id), commit=True,
    )


def insert_traffic_density(approach, density_level, vehicle_count):
    return _run_query(
        "INSERT INTO traffic_density (approach, density_level, vehicle_count) VALUES (%s, %s, %s)",
        (approach, density_level, vehicle_count), commit=True,
    )


def insert_signal_timing(approach, duration, mode):
    return _run_query(
        "INSERT INTO signal_timings (approach, green_duration, mode) VALUES (%s, %s, %s)",
        (approach, duration, mode), commit=True,
    )


def insert_emergency_detection(vehicle_type, approach, confidence):
    return _run_query(
        "INSERT INTO emergency_detections (vehicle_type, approach, confidence) VALUES (%s, %s, %s)",
        (vehicle_type, approach, confidence), commit=True,
    )


def insert_emergency_priority_event(detection_id, approach, start_time):
    return _run_query(
        "INSERT INTO emergency_priority_events (detection_id, approach, start_time) VALUES (%s, %s, %s)",
        (detection_id, approach, start_time), commit=True,
    )


def close_emergency_priority_event(event_id, end_time):
    return _run_query(
        "UPDATE emergency_priority_events SET end_time = %s WHERE id = %s",
        (end_time, event_id), commit=True,
    )


def insert_alert(alert_type, severity, approach, details):
    return _run_query(
        "INSERT INTO alerts (alert_type, severity, approach, details) VALUES (%s, %s, %s, %s)",
        (alert_type, severity, approach, details), commit=True,
    )


def activate_alert(alert_key, alert_type, severity, approach, details):
    """Create one alert for an active condition, serialized by its state row."""
    started = time.perf_counter()
    conn = cursor = None
    failed = False
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "INSERT IGNORE INTO alert_states (alert_key, is_active) VALUES (%s, FALSE)",
            (alert_key,),
        )
        cursor.execute("SELECT is_active FROM alert_states WHERE alert_key = %s FOR UPDATE", (alert_key,))
        state = cursor.fetchone()
        if state and state["is_active"]:
            conn.commit()
            return None
        cursor.execute(
            "INSERT INTO alerts (alert_type, severity, approach, details) VALUES (%s, %s, %s, %s)",
            (alert_type, severity, approach, details),
        )
        alert_id = cursor.lastrowid
        cursor.execute(
            "UPDATE alert_states SET is_active = TRUE, alert_id = %s, last_changed = CURRENT_TIMESTAMP WHERE alert_key = %s",
            (alert_id, alert_key),
        )
        conn.commit()
        return alert_id
    except mysql.connector.Error as err:
        failed = True
        if conn is not None:
            conn.rollback()
        print(f"[DB ERROR] Alert activation failed: {err}")
        return None
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()
        _record_query_metric(started, failed)


def resolve_alert(alert_key):
    return _run_query(
        "UPDATE alert_states SET is_active = FALSE, last_changed = CURRENT_TIMESTAMP WHERE alert_key = %s AND is_active = TRUE",
        (alert_key,), commit=True,
    )


def resolve_predicted_alerts(approach):
    return _run_query(
        "UPDATE alert_states SET is_active = FALSE, last_changed = CURRENT_TIMESTAMP WHERE alert_key LIKE CONCAT('predicted:', %s, ':%') AND is_active = TRUE",
        (approach,), commit=True,
    )


def insert_system_event(source, severity, approach, details):
    return _run_query(
        "INSERT INTO system_events (source, severity, approach, details) VALUES (%s, %s, %s, %s)",
        (source, severity, approach, details), commit=True,
    )


def get_recent_system_events(limit=30):
    return _run_query(
        "SELECT * FROM system_events ORDER BY created_at DESC LIMIT %s",
        (limit,), fetch=True,
    ) or []


def get_system_config():
    rows = _run_query(
        "SELECT setting_value FROM system_settings WHERE setting_key = %s",
        ("traffic_management",), fetch=True,
    )
    if not rows:
        return None
    value = rows[0]["setting_value"]
    return json.loads(value) if isinstance(value, str) else value


def save_system_config(config):
    payload = json.dumps(config, separators=(",", ":"))
    return _run_query(
        "INSERT INTO system_settings (setting_key, setting_value) VALUES (%s, %s) ON DUPLICATE KEY UPDATE setting_value = VALUES(setting_value)",
        ("traffic_management", payload), commit=True,
    ) is not None


def get_admin_by_username(username):
    rows = _run_query(
        "SELECT id, username, password_hash FROM admins WHERE username = %s LIMIT 1",
        (username,), fetch=True,
    )
    return rows[0] if rows else None


def create_admin_account(username, password_hash):
    return _run_query(
        "INSERT INTO admins (username, password_hash) VALUES (%s, %s)",
        (username, password_hash), commit=True,
    )


def get_prediction_history(days=84):
    # Group by the selected weekday expression for strict MySQL SQL modes.
    return _run_query(
        """SELECT approach, DATE(recorded_at) AS sample_day,
                  WEEKDAY(recorded_at) AS weekday, HOUR(recorded_at) AS hour,
                  AVG(vehicle_count) AS avg_vehicles,
                  AVG(density_level = 'High') AS high_ratio, COUNT(*) AS samples
           FROM traffic_density
           WHERE recorded_at >= DATE_SUB(NOW(), INTERVAL %s DAY)
           GROUP BY approach, DATE(recorded_at), WEEKDAY(recorded_at), HOUR(recorded_at)
           ORDER BY sample_day""",
        (days,), fetch=True,
    ) or []


def get_peak_hour_data(days=30):
    return _run_query(
        """SELECT approach, HOUR(crossed_at) AS hour,
                  COUNT(*) / COUNT(DISTINCT DATE(crossed_at)) AS avg_passages,
                  COUNT(DISTINCT DATE(crossed_at)) AS observed_days,
                  COUNT(*) AS total_passages
           FROM vehicle_passages
           WHERE crossed_at >= DATE_SUB(NOW(), INTERVAL %s DAY)
           GROUP BY approach, HOUR(crossed_at) ORDER BY avg_passages DESC""",
        (days,), fetch=True,
    ) or []


def get_passage_trends(period="daily", limit=14):
    periods = {
        # Daily shows hourly counts across the latest rolling 24-hour window.
        "daily": ("DATE_FORMAT(crossed_at, '%Y-%m-%d %H:00')", "DATE_SUB(NOW(), INTERVAL 24 HOUR)", 24),
        # Weekly shows one observed count per calendar day across the latest week.
        "weekly": ("DATE_FORMAT(crossed_at, '%Y-%m-%d')", "DATE_SUB(CURDATE(), INTERVAL 6 DAY)", 7),
        # Monthly retains each observed day for the current calendar month.
        "monthly": ("DATE_FORMAT(crossed_at, '%Y-%m-%d')", "DATE_FORMAT(CURDATE(), '%Y-%m-01')", 31),
    }
    if period not in periods:
        raise ValueError("Unsupported trend period")
    expression, start_expression, period_limit = periods[period]
    end_clause = "AND crossed_at < DATE_ADD(CURDATE(), INTERVAL 1 DAY)" if period == "weekly" else ""
    return _run_query(
        f"""SELECT {expression} AS period, approach, COUNT(*) AS total
            FROM vehicle_passages
            WHERE crossed_at >= {start_expression} {end_clause}
            GROUP BY period, approach ORDER BY period, approach LIMIT %s""",
        (period_limit * 4,), fetch=True,
    ) or []


def get_traffic_count_trends(period="daily"):
    """Return average observed vehicle counts from stored density samples.

    These are camera measurements, not distinct passage events. Grouping the
    actual per-approach samples also keeps approaches visible when a camera
    has detections but its passage counter has not recorded a line crossing.
    """
    periods = {
        "daily": ("DATE_FORMAT(recorded_at, '%Y-%m-%d %H:00')", "DATE_SUB(NOW(), INTERVAL 24 HOUR)", 24),
        "weekly": ("DATE_FORMAT(recorded_at, '%Y-%m-%d')", "DATE_SUB(CURDATE(), INTERVAL 6 DAY)", 7),
        "monthly": ("DATE_FORMAT(recorded_at, '%Y-%m-%d')", "DATE_FORMAT(CURDATE(), '%Y-%m-01')", 31),
    }
    if period not in periods:
        raise ValueError("Unsupported trend period")
    expression, start_expression, period_limit = periods[period]
    end_clause = "AND recorded_at < DATE_ADD(CURDATE(), INTERVAL 1 DAY)" if period == "weekly" else ""
    return _run_query(
        f"""SELECT {expression} AS period, approach,
                  ROUND(AVG(vehicle_count), 2) AS total, COUNT(*) AS samples
           FROM traffic_density
           WHERE recorded_at >= {start_expression} {end_clause}
           GROUP BY period, approach ORDER BY period, approach LIMIT %s""",
        (period_limit * 4,), fetch=True,
    ) or []


def get_recent_alerts(alert_type=None, limit=20):
    if alert_type:
        return _run_query(
            "SELECT * FROM alerts WHERE alert_type = %s ORDER BY created_at DESC LIMIT %s",
            (alert_type, limit), fetch=True,
        ) or []
    return _run_query(
        "SELECT * FROM alerts ORDER BY created_at DESC LIMIT %s",
        (limit,), fetch=True,
    ) or []


def get_report_data(start_date, end_date):
    """Fetch report aggregates for a date range, using tracked passages as flow."""
    import datetime

    start = datetime.datetime.combine(start_date, datetime.time.min)
    end = datetime.datetime.combine(end_date + datetime.timedelta(days=1), datetime.time.min)
    vehicle_totals = _run_query(
        "SELECT vehicle_type, COUNT(*) AS total FROM vehicle_passages WHERE crossed_at >= %s AND crossed_at < %s GROUP BY vehicle_type ORDER BY total DESC",
        (start, end), fetch=True,
    ) or []
    approach_totals = _run_query(
        "SELECT approach, COUNT(*) AS total FROM vehicle_passages WHERE crossed_at >= %s AND crossed_at < %s GROUP BY approach",
        (start, end), fetch=True,
    ) or []
    density_breakdown = _run_query(
        "SELECT density_level, COUNT(*) AS occurrences FROM traffic_density WHERE recorded_at >= %s AND recorded_at < %s GROUP BY density_level",
        (start, end), fetch=True,
    ) or []
    emergency_count = _run_query(
        "SELECT COUNT(*) AS total FROM emergency_detections WHERE detected_at >= %s AND detected_at < %s",
        (start, end), fetch=True,
    ) or []
    emergency_total = emergency_count[0]["total"] if emergency_count else 0
    emergency_by_type = _run_query(
        "SELECT vehicle_type, COUNT(*) AS total FROM emergency_detections WHERE detected_at >= %s AND detected_at < %s GROUP BY vehicle_type",
        (start, end), fetch=True,
    ) or []
    congestion_count = _run_query(
        "SELECT COUNT(*) AS total FROM alerts WHERE alert_type = %s AND created_at >= %s AND created_at < %s",
        ("congestion", start, end), fetch=True,
    ) or []
    congestion_total = congestion_count[0]["total"] if congestion_count else 0
    density_by_approach = _run_query(
        "SELECT approach, density_level, AVG(vehicle_count) AS avg_vehicles, COUNT(*) AS samples FROM traffic_density WHERE recorded_at >= %s AND recorded_at < %s GROUP BY approach, density_level ORDER BY approach, density_level",
        (start, end), fetch=True,
    ) or []
    signal_summary = _run_query(
        "SELECT approach, mode, COUNT(*) AS phases, AVG(green_duration) AS avg_green_seconds FROM signal_timings WHERE recorded_at >= %s AND recorded_at < %s GROUP BY approach, mode ORDER BY approach, mode",
        (start, end), fetch=True,
    ) or []
    emergency_duration = _run_query(
        "SELECT COUNT(*) AS completed_events, AVG(TIMESTAMPDIFF(SECOND, start_time, end_time)) AS avg_duration_seconds FROM emergency_priority_events WHERE start_time >= %s AND start_time < %s AND end_time IS NOT NULL",
        (start, end), fetch=True,
    ) or []
    emergency_response = _run_query(
        """SELECT COUNT(*) AS linked_events,
                  AVG(TIMESTAMPDIFF(MICROSECOND, d.detected_at, e.start_time)) / 1000000 AS avg_detection_to_priority_seconds,
                  MAX(TIMESTAMPDIFF(MICROSECOND, d.detected_at, e.start_time)) / 1000000 AS max_detection_to_priority_seconds
           FROM emergency_priority_events e JOIN emergency_detections d ON d.id = e.detection_id
           WHERE d.detected_at >= %s AND d.detected_at < %s""",
        (start, end), fetch=True,
    ) or []

    def safe_rows(rows):
        return [{key: float(value) if isinstance(value, Decimal) else value
                 for key, value in row.items()} for row in rows]

    density_by_approach = safe_rows(density_by_approach)
    signal_summary = safe_rows(signal_summary)
    emergency_duration = safe_rows(emergency_duration)
    emergency_response = safe_rows(emergency_response)
    available = bool(
        sum(int(row.get("total", 0)) for row in vehicle_totals)
        or sum(int(row.get("total", 0)) for row in approach_totals)
        or sum(int(row.get("occurrences", 0)) for row in density_breakdown)
        or emergency_total
        or sum(int(row.get("phases", 0)) for row in signal_summary)
    )
    return {
        "vehicle_totals": vehicle_totals,
        "approach_totals": approach_totals,
        "density_breakdown": density_breakdown,
        "emergency_total": emergency_total,
        "emergency_by_type": emergency_by_type,
        "congestion_total": congestion_total,
        "density_by_approach": density_by_approach,
        "signal_summary": signal_summary,
        "emergency_duration": emergency_duration[0] if emergency_duration else {},
        "emergency_response": emergency_response[0] if emergency_response else {},
        "records_available": available,
    }


def get_passage_events(start_date, end_date, limit=100000):
    """Return bounded, chronologically ordered tracked passage rows."""
    import datetime

    start = datetime.datetime.combine(start_date, datetime.time.min)
    end = datetime.datetime.combine(end_date + datetime.timedelta(days=1), datetime.time.min)
    return _run_query(
        "SELECT approach, vehicle_type, track_id, crossed_at FROM vehicle_passages WHERE crossed_at >= %s AND crossed_at < %s ORDER BY crossed_at ASC LIMIT %s",
        (start, end, max(1, min(int(limit), 100000))), fetch=True,
    ) or []
