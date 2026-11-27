"""Run the configured four-camera engine briefly and report observed outputs.

This exercises the application's real video workers, YOLO detector, trackers,
smoothed demand, density classifier, and adaptive signal worker. It does not
compare detections with ground truth or claim field accuracy.
"""

import argparse
import json
import time

from control import traffic_engine


def run_live_video_check(observe_seconds=12):
    sources = traffic_engine._resolve_video_sources()
    traffic_engine.start_engine(sources)
    observations = {road: [] for road in traffic_engine.APPROACHES}
    signal_observations = []
    started = time.monotonic()
    deadline = started + max(1, observe_seconds)

    while time.monotonic() < deadline:
        state = traffic_engine.get_state_snapshot()
        signal = state["signal"]
        signal_observations.append({
            "elapsed_seconds": round(time.monotonic() - started, 1),
            "approach": signal.get("approach"),
            "phase": signal.get("phase"),
            "transition_target": signal.get("transition_target"),
            "duration": signal.get("duration"),
            "remaining": signal.get("remaining"),
            "phase_id": signal.get("phase_id"),
            "decision_reason": signal.get("decision_reason"),
        })
        for road, approach in state["approaches"].items():
            if approach.get("last_updated"):
                observations[road].append({
                    "visible_vehicles": approach.get("total", 0),
                    "vehicle_classes": approach.get("counts", {}),
                    "density": approach.get("density"),
                    "smoothed_demand": approach.get("demand_count"),
                    "passages_since_start": approach.get("flow_counts", {}),
                    "source_label": approach.get("source_label"),
                })
        time.sleep(1)

    final_state = traffic_engine.get_state_snapshot()
    approaches = {}
    for road in traffic_engine.APPROACHES:
        configured = sources[road]["path"]
        rows = observations[road]
        final = rows[-1] if rows else {}
        density_changes = []
        for row in rows:
            if row["density"] and (not density_changes or row["density"] != density_changes[-1]):
                density_changes.append(row["density"])
        passage_counts = final.get("passages_since_start", {})
        visible_samples = [row["visible_vehicles"] for row in rows]
        approaches[road] = {
            "source": f"Camera {configured}" if isinstance(configured, int) else str(configured),
            "is_demo_feed": sources[road]["is_demo_feed"],
            "detector_image_size": traffic_engine._runtime[road]["inference_imgsz"],
            "samples_observed": len(rows),
            "visible_vehicle_range": (
                [min(visible_samples), max(visible_samples)] if visible_samples else None
            ),
            "visible_samples_first_five": visible_samples[:5],
            "visible_samples_last_five": visible_samples[-5:],
            "density_changes_observed": density_changes,
            "vehicle_classes_observed": sorted({
                name for row in rows for name in row["vehicle_classes"]
            }),
            "final_visible_vehicles": final.get("visible_vehicles"),
            "final_vehicle_classes": final.get("vehicle_classes", {}),
            "final_density": final.get("density"),
            "final_smoothed_demand": final.get("smoothed_demand"),
            "unique_passages_observed": passage_counts,
            "final_camera_status": traffic_engine._runtime[road]["camera_status"],
            "final_error": traffic_engine._runtime[road]["last_error"],
        }
    phase_groups = []
    for row in signal_observations:
        key = (row["phase_id"], row["phase"], row["approach"], row["transition_target"])
        if not phase_groups or phase_groups[-1]["key"] != key:
            phase_groups.append({
                "key": key,
                "phase_id": row["phase_id"],
                "phase": row["phase"],
                "approach": row["approach"],
                "transition_target": row["transition_target"],
                "duration_samples": [],
                "remaining_samples": [],
                "decision_reason": row["decision_reason"],
            })
        phase_groups[-1]["duration_samples"].append(row["duration"])
        phase_groups[-1]["remaining_samples"].append(row["remaining"])
    for group in phase_groups:
        durations = group.pop("duration_samples")
        remaining = group.pop("remaining_samples")
        group.pop("key")
        group["allocated_duration_seconds"] = durations[0] if durations else None
        group["duration_held_constant"] = len(set(durations)) <= 1
        group["remaining_first_seconds"] = remaining[0] if remaining else None
        group["remaining_last_seconds"] = remaining[-1] if remaining else None
    return {
        "status": "measured_pipeline_run" if all(approaches[r]["samples_observed"] for r in approaches) else "incomplete",
        "observed_seconds": round(time.monotonic() - started, 2),
        "approaches": approaches,
        "signal_phase_observations": phase_groups,
        "signal": final_state["signal"],
        "note": "Observed outputs from configured local feeds and the running application pipeline. Samples are not accuracy metrics; unique passage counts depend on count-line calibration and viewing duration.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=12)
    args = parser.parse_args()
    if args.seconds < 1 or args.seconds > 300:
        parser.error("seconds must be between 1 and 300")
    print(json.dumps(run_live_video_check(args.seconds), indent=2))


if __name__ == "__main__":
    main()
