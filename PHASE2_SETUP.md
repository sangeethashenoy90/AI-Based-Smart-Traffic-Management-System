# Phase 2 setup notes

## Database

For an existing Phase 1 database, apply `db/migration_phase2.sql` once before
starting the app. A new database can be created from `db/schema.sql`. Vehicle
flow reports now count unique tracked line-crossing records in
`vehicle_passages`; older `vehicle_counts` rows are periodic occupancy
snapshots and are intentionally not converted into passage totals.

## Camera calibration

Copy `data/lane_regions.example.json` to `data/lane_regions.json`. Set a
`count_line_y` value between 0 and 1 for each camera. It is the vertical
position of the count line as a fraction of image height. The line is drawn on
the live camera view. Tune it for the direction of travel visible in that
camera.

For lane density, add each lane as a polygon with normalized `[x, y]` vertices
in clockwise or counter-clockwise order. Coordinates range from 0 to 1, with
`[0, 0]` at the top-left. Example shape:

```json
"lanes": {
  "northbound_1": [[0.10, 0.30], [0.42, 0.30], [0.42, 0.95], [0.10, 0.95]]
}
```

The example polygon is illustrative and must be calibrated against the actual
camera image. Until a camera has configured lane polygons, the live API and
dashboard identify lane density as uncalibrated and retain the existing
approach-level vehicle-count density estimate.

## Model files

The general vehicle detector uses `yolo11n.pt`; emergency recognition uses
`models/emergency_model.pt`. Existing model weight files are retained. The
line-crossing tracker uses centroid association, so camera-specific line
placement and a sufficiently frequent detector interval are important for
count quality. Its flow counts are in-memory for the live dashboard and
persisted passage events for historical reports.
