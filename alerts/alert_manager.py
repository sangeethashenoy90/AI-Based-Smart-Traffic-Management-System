from db import db_operations


CONGESTION_ALERT_LEVEL = "High"
_predicted_alert_keys = {}
_active_alert_keys = set()


def check_congestion(approach, density_level, total_count):
    key = f"congestion:{approach}"
    if density_level == CONGESTION_ALERT_LEVEL:
        details = f"{total_count} vehicles detected on {approach}"
        if key not in _active_alert_keys:
            db_operations.activate_alert(
                key,
                "congestion",
                "High",
                approach,
                details
            )
            _active_alert_keys.add(key)
        print(f"[ALERT] Congestion on {approach}: {details}")
    else:
        db_operations.resolve_alert(key)
        _active_alert_keys.discard(key)


def check_predicted_congestion(forecast):
    approach = forecast["approach"]
    if forecast.get("status") != "predicted":
        return
    if forecast.get("expected_congestion"):
        key = f"predicted:{approach}:{forecast['target_at']}"
        previous = _predicted_alert_keys.get(approach)
        if previous and previous != key:
            db_operations.resolve_alert(previous)
        _predicted_alert_keys[approach] = key
        if key not in _active_alert_keys:
            db_operations.activate_alert(
                key,
                "predicted_congestion",
                "High",
                approach,
                f"Historical traffic samples predict high density at {forecast['target_at']} "
                f"({forecast['sample_days']} matching days)."
            )
            _active_alert_keys.add(key)
    else:
        resolve_predicted_congestion(approach)


def resolve_predicted_congestion(approach):
    key = _predicted_alert_keys.pop(approach, None)
    if key:
        db_operations.resolve_alert(key)
        _active_alert_keys.discard(key)
    db_operations.resolve_predicted_alerts(approach)


def raise_emergency_alert(vehicle_type, approach, confidence):
    details = (
        f"{vehicle_type} detected on {approach} "
        f"(confidence {confidence:.2f})"
    )

    key = f"emergency:{approach}"
    if key not in _active_alert_keys:
        db_operations.activate_alert(
            key,
            "emergency",
            "Critical",
            approach,
            details
        )
        _active_alert_keys.add(key)

    print(f"[ALERT] Emergency: {details}")


def resolve_emergency_alert(approach):
    key = f"emergency:{approach}"
    db_operations.resolve_alert(key)
    _active_alert_keys.discard(key)
