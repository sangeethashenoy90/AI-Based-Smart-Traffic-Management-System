"""Lightweight centroid tracker for counting vehicle line crossings."""

from collections import defaultdict
from math import hypot
from threading import RLock
import time


def accumulate_passages(flow_counts, detections, track_ids, passages):
    """Accumulate confirmed line crossings in one approach's count mapping."""
    for passage in passages:
        detection_index = next(
            index for index, item in enumerate(detections)
            if item is passage
        )
        vehicle_type = passage["class"]
        flow_counts[vehicle_type] = flow_counts.get(vehicle_type, 0) + 1
        yield vehicle_type, track_ids[detection_index]


class VehicleTracker:
    def __init__(self, max_distance=90, max_missed=4, line_y=0.72,
                 line_axis="y", line_x=0.5, max_age_seconds=1.5,
                 velocity_smoothing=0.65, clock=None, wall_clock=None):
        self.max_distance = max_distance
        self.max_missed = max_missed
        self.max_age_seconds = max(0.1, float(max_age_seconds))
        self.velocity_smoothing = min(1.0, max(0.0, float(velocity_smoothing)))
        self.line_y = line_y
        self.line_axis = line_axis if line_axis in ("x", "y") else "y"
        self.line_x = line_x
        self._tracks = {}
        self._next_id = 1
        self._clock = clock or time.monotonic
        self._wall_clock = wall_clock or time.time
        self._lock = RLock()

    def _projected_center(self, track, now):
        elapsed = min(self.max_age_seconds, max(0.0, now - track["last_seen"]))
        return (
            track["center"][0] + track["velocity"][0] * elapsed,
            track["center"][1] + track["velocity"][1] * elapsed,
        )

    def update(self, detections, frame_shape):
        """Return (track IDs per detection, newly crossed detections)."""
        height, width = frame_shape[:2]
        now = self._clock()
        observed_at = self._wall_clock()
        centers = [
            ((d["box"][0] + d["box"][2]) / 2,
             (d["box"][1] + d["box"][3]) / 2)
            for d in detections
        ]
        with self._lock:
            candidates = []
            for track_id, track in self._tracks.items():
                age = now - track["last_seen"]
                if age > self.max_age_seconds or track["missed"] > self.max_missed:
                    continue
                predicted_center = self._projected_center(track, now)
                for index, center in enumerate(centers):
                    if track["class"] != detections[index]["class"]:
                        continue
                    distance = hypot(center[0] - predicted_center[0],
                                      center[1] - predicted_center[1])
                    if distance <= self.max_distance:
                        candidates.append((distance, track_id, index))
            used_tracks, used_detections, matched = set(), set(), {}
            for _, track_id, index in sorted(candidates):
                if track_id in used_tracks or index in used_detections:
                    continue
                used_tracks.add(track_id)
                used_detections.add(index)
                matched[index] = track_id

            crossed = []
            position_index = 0 if self.line_axis == "x" else 1
            line = (width * self.line_x if self.line_axis == "x"
                    else height * self.line_y)
            for index, center in enumerate(centers):
                track_id = matched.get(index)
                if track_id is None:
                    track_id = self._next_id
                    self._next_id += 1
                    self._tracks[track_id] = {
                        "center": center,
                        "box": tuple(map(float, detections[index]["box"])),
                        "velocity": (0.0, 0.0),
                        "last_seen": now,
                        "last_seen_at": observed_at,
                        "missed": 0,
                        "was_before_line": center[position_index] < line,
                        "counted": False,
                        "class": detections[index]["class"],
                        "confidence": float(detections[index].get("confidence", 0.0)),
                    }
                    used_tracks.add(track_id)
                    matched[index] = track_id
                track = self._tracks[track_id]
                elapsed = max(0.001, now - track["last_seen"])
                measured_velocity = (
                    (center[0] - track["center"][0]) / elapsed,
                    (center[1] - track["center"][1]) / elapsed,
                )
                old_weight = self.velocity_smoothing
                track["velocity"] = (
                    old_weight * track["velocity"][0] + (1 - old_weight) * measured_velocity[0],
                    old_weight * track["velocity"][1] + (1 - old_weight) * measured_velocity[1],
                )
                is_before_line = center[position_index] < line
                if not track["counted"] and track["was_before_line"] != is_before_line:
                    crossed.append(detections[index])
                    track["counted"] = True
                track["was_before_line"] = is_before_line
                track["center"] = center
                track["box"] = tuple(map(float, detections[index]["box"]))
                track["last_seen"] = now
                track["last_seen_at"] = observed_at
                track["confidence"] = float(detections[index].get("confidence", 0.0))
                track["missed"] = 0

            for track_id in list(self._tracks):
                track = self._tracks[track_id]
                if track_id not in used_tracks:
                    track["missed"] += 1
                    age = now - track["last_seen"]
                    if track["missed"] > self.max_missed or age > self.max_age_seconds:
                        del self._tracks[track_id]

            return [matched.get(i) for i in range(len(detections))], crossed

    def visible_tracks(self, now=None):
        """Return live measured or short-horizon predicted boxes for overlays."""
        now = self._clock() if now is None else float(now)
        tracks = []
        with self._lock:
            for track_id, track in self._tracks.items():
                age = max(0.0, now - track["last_seen"])
                if age > self.max_age_seconds or track["missed"] > self.max_missed:
                    continue
                center_x, center_y = self._projected_center(track, now)
                old_center_x, old_center_y = track["center"]
                dx, dy = center_x - old_center_x, center_y - old_center_y
                x1, y1, x2, y2 = track["box"]
                tracks.append({
                    "class": track["class"],
                    "confidence": track["confidence"],
                    "box": [round(x1 + dx), round(y1 + dy),
                            round(x2 + dx), round(y2 + dy)],
                    "track_id": track_id,
                    "predicted": age > 0.12,
                    "track_age_seconds": round(age, 3),
                    "last_seen_at": track["last_seen_at"],
                })
        return tracks


def lane_counts(detections, frame_shape, lane_regions=None):
    """Count current detections in configured normalized polygon regions.

    Regions map lane names to normalized polygon vertices. With no calibration,
    return None so the UI does not imply an unsupported lane estimate.
    """
    if not lane_regions:
        return None
    import cv2
    import numpy as np

    height, width = frame_shape[:2]
    polygons = {}
    for name, points in lane_regions.items():
        try:
            if len(points) < 3:
                continue
            vertices = [(float(x), float(y)) for x, y in points]
            if any(not (0 <= x <= 1 and 0 <= y <= 1) for x, y in vertices):
                continue
            polygons[name] = np.asarray(
                [(int(x * width), int(y * height)) for x, y in vertices],
                dtype=np.int32
            )
        except (TypeError, ValueError):
            continue
    if not polygons:
        return None
    counts = defaultdict(int, {name: 0 for name in polygons})
    for detection in detections:
        x1, y1, x2, y2 = detection["box"]
        point = (int((x1 + x2) / 2), int(y2))
        for name, polygon in polygons.items():
            if cv2.pointPolygonTest(polygon, point, False) >= 0:
                counts[name] += 1
                break
    return dict(counts)
