# Signal timing limits
MIN_GREEN_SECONDS = 10
MAX_GREEN_SECONDS = 45

# Base green duration for each traffic density level
DENSITY_TO_BASE_DURATION = {
    "Low": 15,
    "Medium": 25,
    "High": 40
}


class SignalController:
    def __init__(self):
        self.manual_override = None
        self.current_mode = "auto"

    def calculate_green_duration(self, density_level):
        """
        Convert traffic density into a green signal duration.

        The result is always kept between the
        minimum and maximum allowed durations.
        """

        base = DENSITY_TO_BASE_DURATION.get(
            density_level,
            MIN_GREEN_SECONDS
        )

        clamped = max(
            MIN_GREEN_SECONDS,
            min(base, MAX_GREEN_SECONDS)
        )

        return clamped

    def set_manual_override(self, approach, duration):
        """
        Manually set the approach and green duration.

        Duration is automatically limited to the
        allowed minimum and maximum.
        """

        duration = max(
            MIN_GREEN_SECONDS,
            min(duration, MAX_GREEN_SECONDS)
        )

        self.manual_override = {
            "approach": approach,
            "duration": duration
        }

        self.current_mode = "manual"

    def clear_manual_override(self):
        """Return the controller to automatic mode."""

        self.manual_override = None
        self.current_mode = "auto"

    def decide_signal(self, approach, density_level):
        """
        Decide the current signal timing.

        Manual override takes priority over
        automatic density-based timing.
        """

        if self.manual_override:
            return {
                "approach": self.manual_override["approach"],
                "duration": self.manual_override["duration"],
                "mode": "manual"
            }

        duration = self.calculate_green_duration(
            density_level
        )

        return {
            "approach": approach,
            "duration": duration,
            "mode": "auto"
        }