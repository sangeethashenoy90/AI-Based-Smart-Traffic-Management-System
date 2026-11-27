# Phase 3 setup

Phase 3 extends the existing Flask/OpenCV/YOLO11 traffic application. It does
not control physical signal hardware; the signal phases and clearance intervals
are software-prototype state.

## Database upgrade

For an existing database, apply migrations in order:

1. `db/migration_phase2.sql` if it has not already been applied.
2. `db/migration_phase3.sql` once.

New databases should be created from `db/schema.sql`. Phase 3 uses MySQL JSON
columns and therefore expects MySQL 5.7 or later. Configure `DB_HOST`,
`DB_USER`, `DB_PASSWORD`, and `DB_NAME` in `.env` before running migrations.

## Administrator account

Create an account interactively so the password is hashed before storage:

```powershell
python -m db.create_admin
```

Set a stable, random `FLASK_SECRET_KEY` in `.env`, then restart the app and open
`/admin`. Only an authenticated administrator can read or save system settings.
The settings form validates density thresholds, prediction lookback, green-time
bounds, yellow/all-red clearance, fairness limits, local camera sources, count
lines, and normalized lane polygons. Camera source changes require an app
restart; validated timing and lane settings apply while the process is running.

## Historical predictions and analytics

Forecasts use prior `traffic_density` samples for matching weekday/hour slots.
They are withheld as “insufficient history” until the configured number of
matching sample days exists. Peak-hour, daily, weekly, and monthly flow
analytics use tracked records in `vehicle_passages`. Phase 1 occupancy snapshots
are not treated as unique vehicle trips. Empty history is shown as unavailable;
the app does not generate sample traffic values.

The dashboard's performance panel reports camera/feed age, detection rate,
model inference latency, full processing latency, errors, and recorded camera or
inference events. Demo file feeds remain labeled as demo feeds.

## Tests

Run the test suite from the project root:

```powershell
python -m pytest -p no:cacheprovider
```

The added tests cover seasonal forecasts and insufficient-history behavior,
configuration validation, admin session/config save behavior, alert
deduplication, fairness and green-time bounds. Existing detection, tracking,
density, emergency, and signal tests remain part of the suite.
