from collections import defaultdict, deque


# Configurable thresholds
DENSITY_THRESHOLDS = {
    "low_max": 3,       # 0-3 vehicles = Low
    "medium_max": 7     # 4-7 = Medium, 8+ = High
}


def calculate_density(vehicle_type_counts, thresholds=None):
    """
    Calculate traffic density for one approach.

    Example:
        {"car": 3, "bus": 1}

    Returns:
        ("Medium", 4)
    """

    thresholds = thresholds or DENSITY_THRESHOLDS
    total = sum(vehicle_type_counts.values())

    if total <= thresholds["low_max"]:
        level = "Low"
    elif total <= thresholds["medium_max"]:
        level = "Medium"
    else:
        level = "High"

    return level, total
class TrafficDemandSmoother:
    """Short rolling mean for observed approach and calibrated lane occupancy."""

    def __init__(self, window_size=5):
        if window_size < 1:
            raise ValueError("window_size must be positive")
        self.window_size = window_size
        self._total = deque(maxlen=window_size)
        self._lanes = defaultdict(lambda: deque(maxlen=window_size))

    def update(self, total, lane_counts=None):
        self._total.append(float(total))
        total_mean = sum(self._total) / len(self._total)
        lane_means = {}
        for lane, count in (lane_counts or {}).items():
            samples = self._lanes[lane]
            samples.append(float(count))
            lane_means[lane] = sum(samples) / len(samples)
        return total_mean, lane_means
