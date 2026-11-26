import mysql.connector
import os
from dotenv import load_dotenv

load_dotenv()


def get_connection():
    return mysql.connector.connect(
        host=os.environ.get("DB_HOST"),
        user=os.environ.get("DB_USER"),
        password=os.environ.get("DB_PASSWORD"),
        database=os.environ.get("DB_NAME")
    )


def _run_query(query, params=None, fetch=False, commit=False):
    """Execute a database query safely."""
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(query, params or ())

        result = None

        if fetch:
            result = cursor.fetchall()

        if commit:
            conn.commit()
            result = cursor.lastrowid

        cursor.close()
        conn.close()

        return result

    except mysql.connector.Error as err:
        print(f"[DB ERROR] {err} - continuing without database write.")
        return None


def insert_vehicle_count(approach, vehicle_type, count):
    return _run_query(
        """
        INSERT INTO vehicle_counts
        (approach, vehicle_type, count)
        VALUES (%s, %s, %s)
        """,
        (approach, vehicle_type, count),
        commit=True
    )


def insert_traffic_density(approach, density_level, vehicle_count):
    return _run_query(
        """
        INSERT INTO traffic_density
        (approach, density_level, vehicle_count)
        VALUES (%s, %s, %s)
        """,
        (approach, density_level, vehicle_count),
        commit=True
    )


def insert_signal_timing(approach, duration, mode):
    return _run_query(
        """
        INSERT INTO signal_timings
        (approach, green_duration, mode)
        VALUES (%s, %s, %s)
        """,
        (approach, duration, mode),
        commit=True
    )


def insert_emergency_detection(vehicle_type, approach, confidence):
    return _run_query(
        """
        INSERT INTO emergency_detections
        (vehicle_type, approach, confidence)
        VALUES (%s, %s, %s)
        """,
        (vehicle_type, approach, confidence),
        commit=True
    )


def insert_emergency_priority_event(detection_id, approach, start_time):
    return _run_query(
        """
        INSERT INTO emergency_priority_events
        (detection_id, approach, start_time)
        VALUES (%s, %s, %s)
        """,
        (detection_id, approach, start_time),
        commit=True
    )


def close_emergency_priority_event(event_id, end_time):
    return _run_query(
        """
        UPDATE emergency_priority_events
        SET end_time = %s
        WHERE id = %s
        """,
        (end_time, event_id),
        commit=True
    )


def insert_alert(alert_type, severity, approach, details):
    return _run_query(
        """
        INSERT INTO alerts
        (alert_type, severity, approach, details)
        VALUES (%s, %s, %s, %s)
        """,
        (alert_type, severity, approach, details),
        commit=True
    )


def get_recent_alerts(alert_type=None, limit=20):
    if alert_type:
        return _run_query(
            """
            SELECT *
            FROM alerts
            WHERE alert_type = %s
            ORDER BY created_at DESC
            LIMIT %s
            """,
            (alert_type, limit),
            fetch=True
        ) or []

    return _run_query(
        """
        SELECT *
        FROM alerts
        ORDER BY created_at DESC
        LIMIT %s
        """,
        (limit,),
        fetch=True
    ) or []
def get_report_data(start_date, end_date):
    """
    Get complete traffic analytics for the selected date range.
    """

    import datetime

    start_datetime = datetime.datetime.combine(
        start_date,
        datetime.time.min
    )

    end_datetime = (
        datetime.datetime.combine(
            end_date,
            datetime.time.min
        ) + datetime.timedelta(days=1)
    )

    # 1. Vehicle totals by type
    vehicle_totals = _run_query(
        """
        SELECT
            vehicle_type,
            SUM(count) AS total
        FROM vehicle_counts
        WHERE recorded_at >= %s
        AND recorded_at < %s
        GROUP BY vehicle_type
        ORDER BY total DESC
        """,
        (start_datetime, end_datetime),
        fetch=True
    ) or []

    # 2. Vehicle totals by approach
    approach_totals = _run_query(
        """
        SELECT
            approach,
            SUM(count) AS total
        FROM vehicle_counts
        WHERE recorded_at >= %s
        AND recorded_at < %s
        GROUP BY approach
        """,
        (start_datetime, end_datetime),
        fetch=True
    ) or []

    # 3. Traffic density breakdown
    density_breakdown = _run_query(
        """
        SELECT
            density_level,
            COUNT(*) AS occurrences
        FROM traffic_density
        WHERE recorded_at >= %s
        AND recorded_at < %s
        GROUP BY density_level
        """,
        (start_datetime, end_datetime),
        fetch=True
    ) or []

    # 4. Total emergency detections
    emergency_count = _run_query(
        """
        SELECT COUNT(*) AS total
        FROM emergency_detections
        WHERE detected_at >= %s
        AND detected_at < %s
        """,
        (start_datetime, end_datetime),
        fetch=True
    ) or []

    emergency_total = (
        emergency_count[0]["total"]
        if emergency_count else 0
    )

    # 5. Emergency vehicles by type
    emergency_by_type = _run_query(
        """
        SELECT
            vehicle_type,
            COUNT(*) AS total
        FROM emergency_detections
        WHERE detected_at >= %s
        AND detected_at < %s
        GROUP BY vehicle_type
        """,
        (start_datetime, end_datetime),
        fetch=True
    ) or []

    # 6. Congestion alerts
    congestion_count = _run_query(
        """
        SELECT COUNT(*) AS total
        FROM alerts
        WHERE alert_type = %s
        AND created_at >= %s
        AND created_at < %s
        """,
        ("congestion", start_datetime, end_datetime),
        fetch=True
    ) or []

    congestion_total = (
        congestion_count[0]["total"]
        if congestion_count else 0
    )

    return {
        "vehicle_totals": vehicle_totals,
        "approach_totals": approach_totals,
        "density_breakdown": density_breakdown,
        "emergency_total": emergency_total,
        "emergency_by_type": emergency_by_type,
        "congestion_total": congestion_total
    }