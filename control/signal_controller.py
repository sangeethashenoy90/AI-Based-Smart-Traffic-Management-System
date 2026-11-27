import time


# Signal timing limits
MIN_GREEN_SECONDS = 10
MAX_GREEN_SECONDS = 45

# Base green duration for each traffic density level
DENSITY_TO_BASE_DURATION = {
    "Low": 15,
    "Medium": 25,
    "High": 40,
}


class SignalPhaseClock:
    """Monotonic, fixed-duration clock for one green or clearance phase."""

    def __init__(self, clock=None):
        self._clock = clock or time.monotonic
        self.duration = 0.0
        self.deadline = self._clock()

    def start(self, duration_seconds):
        self.duration = max(0.0, float(duration_seconds))
        self.deadline = self._clock() + self.duration
        return self.duration

    def remaining(self):
        return max(0.0, self.deadline - self._clock())


class SignalController:
    def __init__(self):
        self.manual_override = None
        self.current_mode = "auto"

    def calculate_green_duration(
        self,
        density_level,
        vehicle_count=None,
        predicted_density=None,
        settings=None,
        density_thresholds=None,
    ):
        """Calculate a bounded green duration from observed and predicted demand."""
        settings = settings or {}
        green_seconds = settings.get("green_seconds", DENSITY_TO_BASE_DURATION)
        minimum = int(settings.get("min_green_seconds", MIN_GREEN_SECONDS))
        maximum = int(settings.get("max_green_seconds", MAX_GREEN_SECONDS))
        levels = ("Low", "Medium", "High")
        if predicted_density in levels and density_level in levels:
            density_level = levels[max(levels.index(density_level), levels.index(predicted_density))]
        base = int(green_seconds.get(density_level, minimum))
        thresholds = density_thresholds or {"low_max": 3, "medium_max": 7}
        measured_count = int(vehicle_count or 0)
        excess = max(0, measured_count - int(thresholds["low_max"]))
        base += int(excess * float(settings.get("queue_bonus_seconds_per_vehicle", 0)))

        if vehicle_count is not None and measured_count <= 0 and predicted_density not in ("Medium", "High"):
            return minimum

        return max(minimum, min(base, maximum))

    def set_manual_override(self, approach, duration):
        """Set a bounded manual approach override."""
        duration = max(MIN_GREEN_SECONDS, min(duration, MAX_GREEN_SECONDS))
        self.manual_override = {"approach": approach, "duration": duration}
        self.current_mode = "manual"

    def clear_manual_override(self):
        """Return to automatic operation."""
        self.manual_override = None
        self.current_mode = "auto"

    def decide_signal(self, approach, density_level, **timing_inputs):
        """Decide signal state, honoring manual override when configured."""
        if self.manual_override:
            return {
                "approach": self.manual_override["approach"],
                "duration": self.manual_override["duration"],
                "mode": "manual",
            }
        duration = self.calculate_green_duration(density_level, **timing_inputs)
        return {"approach": approach, "duration": duration, "mode": "auto"}
