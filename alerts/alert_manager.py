import datetime
from db import db_operations


CONGESTION_ALERT_LEVEL = "High"
ALERT_COOLDOWN_SECONDS = 30

_last_alert_time = {}


def _cooldown_ok(key):
    now = datetime.datetime.now()

    last = _last_alert_time.get(key)

    if last is None or (now - last).total_seconds() >= ALERT_COOLDOWN_SECONDS:
        _last_alert_time[key] = now
        return True

    return False


def check_congestion(approach, density_level, total_count):
    if (
        density_level == CONGESTION_ALERT_LEVEL
        and _cooldown_ok(f"congestion_{approach}")
    ):
        details = f"{total_count} vehicles detected on {approach}"

        db_operations.insert_alert(
            "congestion",
            "High",
            approach,
            details
        )

        print(f"[ALERT] Congestion on {approach}: {details}")


def raise_emergency_alert(vehicle_type, approach, confidence):
    details = (
        f"{vehicle_type} detected on {approach} "
        f"(confidence {confidence:.2f})"
    )

    db_operations.insert_alert(
        "emergency",
        "Critical",
        approach,
        details
    )

    print(f"[ALERT] Emergency: {details}")