from alerts import alert_manager


def test_congestion_alerts_are_one_per_active_episode(monkeypatch):
    created, resolved = [], []
    monkeypatch.setattr(alert_manager.db_operations, "activate_alert", lambda *args: created.append(args))
    monkeypatch.setattr(alert_manager.db_operations, "resolve_alert", lambda key: resolved.append(key))
    key = "congestion:North"
    alert_manager._active_alert_keys.discard(key)

    alert_manager.check_congestion("North", "High", 10)
    alert_manager.check_congestion("North", "High", 11)
    assert len(created) == 1
    alert_manager.check_congestion("North", "Low", 1)
    alert_manager.check_congestion("North", "High", 9)
    assert len(created) == 2
    assert resolved == [key]


def test_predicted_and_emergency_alerts_are_deduplicated(monkeypatch):
    created, resolved = [], []
    monkeypatch.setattr(alert_manager.db_operations, "activate_alert", lambda *args: created.append(args))
    monkeypatch.setattr(alert_manager.db_operations, "resolve_alert", lambda key: resolved.append(key))
    monkeypatch.setattr(alert_manager.db_operations, "resolve_predicted_alerts", lambda approach: resolved.append(f"predicted:{approach}:*"))
    alert_manager._active_alert_keys.clear()
    alert_manager._predicted_alert_keys.clear()

    forecast = {
        "approach": "West", "target_at": "2025-01-01T18:00",
        "status": "predicted", "expected_congestion": True, "sample_days": 4,
    }
    alert_manager.check_predicted_congestion(forecast)
    alert_manager.check_predicted_congestion(forecast)
    alert_manager.raise_emergency_alert("police", "West", 0.91)
    alert_manager.raise_emergency_alert("police", "West", 0.91)
    assert len(created) == 2

    alert_manager.resolve_predicted_congestion("West")
    alert_manager.resolve_emergency_alert("West")
    assert "predicted:West:*" in resolved
    assert "emergency:West" in resolved
