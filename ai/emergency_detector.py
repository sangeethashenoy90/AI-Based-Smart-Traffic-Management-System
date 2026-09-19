# PLACEHOLDER:
# Simulates emergency vehicle detection until a
# custom-trained YOLO model is available.
#
# The real version will use a fine-tuned YOLO model
# to detect ambulance, fire truck, and police vehicle.

CONFIDENCE_THRESHOLD = 0.5

simulated_trigger = {
    "active": False,
    "vehicle_type": None,
    "approach": None
}


def trigger_simulated_emergency(vehicle_type, approach):
    """
    Simulate an emergency vehicle detection.

    Example:
        trigger_simulated_emergency(
            "ambulance",
            "Approach B"
        )
    """

    simulated_trigger["active"] = True
    simulated_trigger["vehicle_type"] = vehicle_type
    simulated_trigger["approach"] = approach


def clear_simulated_emergency():
    """Clear the simulated emergency detection."""

    simulated_trigger["active"] = False
    simulated_trigger["vehicle_type"] = None
    simulated_trigger["approach"] = None


def detect_emergency_vehicle(frame=None):
    """
    Return emergency vehicle information if one is detected.

    Currently uses the simulated trigger.

    Returns:
        {
            "vehicle_type": str,
            "approach": str,
            "confidence": float
        }

        or None if no emergency vehicle is detected.
    """

    if simulated_trigger["active"]:
        return {
            "vehicle_type": simulated_trigger["vehicle_type"],
            "approach": simulated_trigger["approach"],
            "confidence": 0.95
        }

    return None