def assign_approach(box, frame_width):
    """
    Assign a detected vehicle to an approach.

    For now:
    - Left half  -> Approach A
    - Right half -> Approach B

    This is a simple prototype approach and can be
    adjusted later based on the actual camera view.
    """

    x1, _, x2, _ = box
    center_x = (x1 + x2) / 2

    if center_x < frame_width / 2:
        return "Approach A"
    else:
        return "Approach B"


def count_by_approach_and_type(detections, frame_width):
    """
    Count detected vehicles by approach and vehicle type.

    Example result:
    {
        "Approach A": {
            "car": 2,
            "bus": 1
        },
        "Approach B": {
            "truck": 1,
            "motorcycle": 2
        }
    }
    """

    counts = {}

    for det in detections:
        approach = assign_approach(det["box"], frame_width)
        vehicle_type = det["class"]

        if approach not in counts:
            counts[approach] = {}

        counts[approach][vehicle_type] = (
            counts[approach].get(vehicle_type, 0) + 1
        )

    return counts

def count_vehicle_types(detections):
    """
    Counts vehicles by type for a single road's frame.
    No left/right split needed — every detection in this frame
    already belongs to one road.
    Returns: {"car": 2, "bus": 1, ...}
    """
    counts = {}

    for det in detections:
        vehicle_type = det["class"]
        counts[vehicle_type] = (
            counts.get(vehicle_type, 0) + 1
        )

    return counts