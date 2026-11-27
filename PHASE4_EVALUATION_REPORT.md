# Phase 4 evaluation results

Evaluation run: 2026-11-27, against this project's installed model files and
configured MySQL database. These results describe the local test inputs and
stored rows only; they are not city-wide or field-validated performance.

## Detection accuracy and counting

The repository contains 1,487 image files and no YOLO `.txt` label files.
There is also no manually verified approach count sheet. Precision, recall,
F1, mAP, missed-detection rate, false-positive rate, and count accuracy are
therefore **unavailable**. The annotation-driven evaluator and count comparison
tool are ready to run once those references are provided. Unlabeled images are
not counted as negative examples.

## Local inference benchmark

Measured sequentially on 30 frames from each local video using this host's
current model/runtime. The benchmark includes video-read and model-warm-up time
in total processing FPS; mean and p95 are per-frame inference duration.

| Task/input | Frames | Model detections returned | Processing FPS | Mean inference | p95 inference | End RSS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Vehicle model, `traffic1.mp4` | 30 | 151 | 5.679 | 149.726 ms | 43.145 ms | 400.19 MB |
| Emergency model, first 30 frames of `ambulance1.mp4` | 30 | 0 | 8.346 | 113.922 ms | 94.499 ms | 404.76 MB |

The emergency run produced no detections in that short segment. With no frame
annotations, that cannot be classified as a false negative or used to estimate
recall; it does mean the emergency model needs a labeled validation pass before
its recall can be claimed. This run made no database calls.

## Database records and signal replay

MySQL connectivity was checked with read-only queries. The database contained
46 `vehicle_passages` rows, all from the East approach, between 2026-11-27
12:59:32 and 14:24:19. The daily report showed 45 linked emergency priority
events and a mean detection-to-priority interval of 0.667 seconds (maximum
1.000 second). Those are stored application timestamps; the database does not
identify whether the source feed was a demonstration or a live camera.

Using those 46 recorded arrivals and the configured green-time/clearance
settings, the software replay estimated mean waiting time at 35.90 seconds for
the fixed 20-second baseline and 6.47 seconds for the adaptive policy, a
81.98% reduction in this replay. All 46 arrivals were East; the other three
approaches had no arrivals in this sample. The replay assumes a discharge rate
of 0.25 vehicles per green second and is **not observed waiting time** or a
hardware test. The sample is too narrow to establish general performance.

## Test and application checks

The complete automated suite passed: 65 tests.
Flask dashboard, signal, alert, report, and admin pages returned HTTP 200;
analytics, monitoring, alerts and JSON/CSV/PDF report endpoints returned 200;
unauthenticated admin configuration returned 401. A strict MySQL SQL mode
issue in the Phase 3 prediction-history grouping was found during the live API
check and corrected to group by the selected weekday expression; the live
analytics endpoint then returned 200 with twelve forecast slots and no
prediction query error.

Run the tests and repeat benchmarks using the commands in
[`PHASE4_SETUP.md`](PHASE4_SETUP.md). Benchmark results vary with host, model,
input, and warm-up state.
