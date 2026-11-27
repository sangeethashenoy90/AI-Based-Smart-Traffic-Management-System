"""Lightweight centroid tracker for counting vehicle line crossings."""

from collections import defaultdict
from math import hypot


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
    def __init__(self, max_distance=90, max_missed=4, line_y=0.72):
        self.max_distance = max_distance
        self.max_missed = max_missed
        self.line_y = line_y
        self._tracks = {}
        self._next_id = 1

    def update(self, detections, frame_shape):
        """Return (track IDs per detection, newly crossed detections)."""
        height, width = frame_shape[:2]
        centers = [
            ((d["box"][0] + d["box"][2]) / 2,
             (d["box"][1] + d["box"][3]) / 2)
            for d in detections
        ]
        candidates = []
        for track_id, track in self._tracks.items():
            for index, center in enumerate(centers):
                if track["class"] != detections[index]["class"]:
                    continue
                distance = hypot(center[0] - track["center"][0],
                                  center[1] - track["center"][1])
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
        line = height * self.line_y
        for index, center in enumerate(centers):
            track_id = matched.get(index)
            if track_id is None:
                track_id = self._next_id
                self._next_id += 1
                self._tracks[track_id] = {
                    "center": center, "missed": 0,
                    "was_above": center[1] < line, "counted": False,
                    "class": detections[index]["class"],
                }
                used_tracks.add(track_id)
                matched[index] = track_id
            track = self._tracks[track_id]
            is_above = center[1] < line
            if not track["counted"] and track["was_above"] != is_above:
                crossed.append(detections[index])
                track["counted"] = True
            track["was_above"] = is_above
            track["center"] = center
            track["missed"] = 0

        for track_id in list(self._tracks):
            if track_id not in used_tracks:
                self._tracks[track_id]["missed"] += 1
                if self._tracks[track_id]["missed"] > self.max_missed:
                    del self._tracks[track_id]

        return [matched.get(i) for i in range(len(detections))], crossed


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
