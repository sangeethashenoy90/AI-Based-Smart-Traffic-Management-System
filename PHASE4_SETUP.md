# Phase 4 evaluation, security, and reporting

Phase 4 stays in the current Flask/MySQL/YOLO11 app. The signal comparison is a
software replay from stored `vehicle_passages`; it is an estimate under the
listed discharge and clearance assumptions, not a field measurement or a
physical signal controller. Detection and manual count accuracy are withheld
until labeled images or manual count references are supplied.

## Setup and migrations

Install the project requirements, configure `.env`, and apply the existing
migrations only if they have not already been applied:

1. `db/migration_phase2.sql`
2. `db/migration_phase3.sql`

Phase 4 adds no MySQL tables or columns, so it requires no new migration. Keep
`.env` out of source control. In production, set a stable random
`FLASK_SECRET_KEY`, set `APP_ENV=production`, and serve over HTTPS with
`FLASK_COOKIE_SECURE=true`. Admin passwords continue to use Werkzeug password
hashes; sign-in failures are rate-limited per client IP.

## Full tests

From the repository root:

```powershell
python -m pip install -r requirements.txt
python -m pytest -p no:cacheprovider
```

The suite covers the existing detection/tracking/density/signal/emergency paths,
four-approach flow, evaluation metrics, fairness replay, admin authentication,
reports, and API responses. Database integration tests should use a dedicated
test database and must not be run against production data.

## Evaluation commands

Detection evaluation requires YOLO-format `.txt` ground-truth labels with the
same class ID map as the selected model. Labels use `class x_center y_center
width height` normalized to `[0,1]`. A folder of images without corresponding
labels is not scored as negative data.

```powershell
python -m evaluation.vision_evaluate --images <image-folder> --labels <label-folder> --model yolo11n.pt --task vehicles --output vehicle-evaluation.json
python -m evaluation.vision_evaluate --images <image-folder> --labels <label-folder> --model models/emergency_model.pt --task emergency --output emergency-evaluation.json
```

Run detector throughput and latency on an actual local video or camera source:

```powershell
python -m evaluation.runtime_benchmark --source <video-path-or-camera-index> --task vehicles --frames 300
python -m evaluation.runtime_benchmark --source <video-path-or-camera-index> --task emergency --approach North --frames 300
```

For a manually reviewed count sheet, create JSON such as
`{"North": 12, "South": 9, "East": 4, "West": 7}` and compare it with
MySQL passage records:

```powershell
python -m evaluation.count_validate --start 2026-01-01 --end 2026-01-01 --manual manual-counts.json
```

The report page/API supports JSON, CSV, and PDF (`/api/report?type=weekly&format=csv`
or `format=pdf`). The report includes database-record availability, vehicle and
approach totals, density samples, congestion alerts, emergency events and
response timing, plus fixed/adaptive replay results when passage records exist.

## Current data limitations

The repository's current image folders contain no YOLO annotation files, and
there is no manual verified count sheet. Consequently precision, recall, F1,
mAP, and count accuracy are currently **unavailable**; the evaluator produces
those measurements only after receiving labeled data. Emergency response
latency is measured from database detection and priority timestamps when linked
events exist. Signal waiting-time comparison is labeled as a replay estimate
from historical passages and configured settings.
