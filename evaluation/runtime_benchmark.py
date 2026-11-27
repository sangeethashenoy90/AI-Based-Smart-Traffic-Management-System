"""Measure the installed detector on a supplied real video or camera source."""

import argparse
import json
import statistics
import time

import cv2

from ai.detector import detect_vehicles
from db.db_operations import get_query_performance_snapshot


def benchmark_source(source, max_frames=300, task="vehicles", approach="North"):
    if task not in ("vehicles", "emergency"):
        raise ValueError("task must be vehicles or emergency")
    detector = detect_vehicles
    if task == "emergency":
        from ai.emergency_detector import detect_emergency_vehicle
        detector = lambda frame: detect_emergency_vehicle(frame, approach)
    numeric_source = int(source) if str(source).isdigit() else source
    capture = cv2.VideoCapture(numeric_source)
    if not capture.isOpened():
        raise RuntimeError(f"Could not open the supplied video or camera source: {source}")
    latencies = []
    detections_seen = 0
    frames = 0
    started = time.perf_counter()
    query_start = get_query_performance_snapshot()
    try:
        while frames < max_frames:
            ok, frame = capture.read()
            if not ok:
                break
            tick = time.perf_counter()
            detections = detector(frame)
            detections_seen += len(detections) if isinstance(detections, list) else int(bool(detections))
            latencies.append(time.perf_counter() - tick)
            frames += 1
    finally:
        capture.release()
    elapsed = time.perf_counter() - started
    try:
        import psutil
        rss_mb = psutil.Process().memory_info().rss / (1024 * 1024)
        memory_source = "psutil process RSS"
    except ImportError:
        rss_mb = None
        memory_source = "unavailable (install psutil)"
    return {
        "status": "measured" if frames else "unavailable",
        "source": str(source), "task": task, "approach": approach if task == "emergency" else None,
        "frames_processed": frames,
        "detections_returned": detections_seen,
        "elapsed_seconds": round(elapsed, 4),
        "processing_fps": round(frames / elapsed, 3) if elapsed else None,
        "inference_latency_ms_mean": round(statistics.mean(latencies) * 1000, 3) if latencies else None,
        "inference_latency_ms_p95": round(sorted(latencies)[min(len(latencies)-1, int(len(latencies)*0.95))] * 1000, 3) if latencies else None,
        "process_memory_rss_mb": round(rss_mb, 2) if rss_mb is not None else None,
        "memory_source": memory_source,
        "database_query_metrics": get_query_performance_snapshot(query_start),
        "note": "Inference and memory results are measured on this host and input; they are not accuracy scores.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, help="Local video path or camera index")
    parser.add_argument("--frames", type=int, default=300)
    parser.add_argument("--task", choices=("vehicles", "emergency"), default="vehicles")
    parser.add_argument("--approach", choices=("North", "South", "East", "West"), default="North")
    parser.add_argument("--output", default="")
    args = parser.parse_args()
    if args.frames < 1:
        parser.error("--frames must be positive")
    report = benchmark_source(args.source, args.frames, args.task, args.approach)
    encoded = json.dumps(report, indent=2)
    if args.output:
        from pathlib import Path
        Path(args.output).write_text(encoded + "\n", encoding="utf-8")
    print(encoded)


if __name__ == "__main__":
    main()
