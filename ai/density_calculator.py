# Configurable thresholds
DENSITY_THRESHOLDS = {
    "low_max": 3,       # 0-3 vehicles = Low
    "medium_max": 7     # 4-7 = Medium, 8+ = High
}


def calculate_density(vehicle_type_counts):
    """
    Calculate traffic density for one approach.

    Example:
        {"car": 3, "bus": 1}

    Returns:
        ("Medium", 4)
    """

    total = sum(vehicle_type_counts.values())

    if total <= DENSITY_THRESHOLDS["low_max"]:
        level = "Low"
    elif total <= DENSITY_THRESHOLDS["medium_max"]:
        level = "Medium"
    else:
        level = "High"

    return level, total