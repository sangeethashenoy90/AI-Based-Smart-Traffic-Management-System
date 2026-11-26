import time


APPROACHES = ["North", "South", "East", "West"]

DENSITY_SCORES = {
    "Low": 0,
    "Medium": 10,
    "High": 20
}

# Maximum waiting-time bonus
MAX_WAITING_BONUS = 20

# Vehicle-count weight
VEHICLE_WEIGHT = 2


class TrafficPriorityManager:
    """
    Selects the next traffic approach using:
    - Vehicle count
    - Traffic density
    - Waiting time
    - Fairness
    - Emergency priority
    """

    def __init__(self):

        self.last_served = {
            approach: time.monotonic()
            for approach in APPROACHES
        }

        self.last_selected = None

    def calculate_priority_score(
        self,
        vehicle_count,
        density,
        waiting_time
    ):
        """
        Calculate the priority score of an approach.
        """

        vehicle_score = (
            max(0, vehicle_count) * VEHICLE_WEIGHT
        )

        density_score = DENSITY_SCORES.get(
            density,
            0
        )

        waiting_bonus = min(
            max(0, waiting_time / 3),
            MAX_WAITING_BONUS
        )

        total_score = (
            vehicle_score
            + density_score
            + waiting_bonus
        )

        return round(total_score, 2)

    def select_approach(
        self,
        traffic_data,
        emergency=None,
        exclude_approach=None
    ):
        """
        Select the highest-priority approach.

        traffic_data example:

        {
            "North": {
                "total": 18,
                "density": "High"
            },
            "South": {
                "total": 5,
                "density": "Low"
            }
        }

        emergency example:

        {
            "approach": "South",
            "vehicle_type": "ambulance"
        }
        """

        current_time = time.monotonic()

        # ----------------------------------
        # 1. Emergency priority
        # ----------------------------------

        if emergency:

            emergency_approach = (
                emergency.get("approach")
            )

            if emergency_approach not in APPROACHES:
                raise ValueError(
                    "Invalid emergency approach"
                )

            self.last_selected = emergency_approach

            self.last_served[emergency_approach] = (
                current_time
            )

            return {
                "approach": emergency_approach,
                "mode": "emergency",
                "score": None,
                "reason": (
                    "Emergency vehicle detected: "
                    + str(
                        emergency.get(
                            "vehicle_type",
                            "Unknown"
                        )
                    )
                )
            }

        # ----------------------------------
        # 2. Calculate road priority scores
        # ----------------------------------

        scores = {}

        eligible_approaches = [
            approach
            for approach in APPROACHES
            if approach != exclude_approach
        ]

        # Fallback: consider all roads if none are eligible.
        if not eligible_approaches:
            eligible_approaches = APPROACHES

        for approach in eligible_approaches:

            # Avoid giving consecutive green signals
            # to the same road when other roads exist.
            if approach == exclude_approach:
                continue

            data = traffic_data.get(
                approach,
                {}
            )

            vehicle_count = max(
                0,
                int(data.get("total", 0))
            )

            density = data.get(
                "density",
                "Low"
            )

            waiting_time = max(
                0,
                current_time
                - self.last_served[approach]
            )

            score = self.calculate_priority_score(
                vehicle_count,
                density,
                waiting_time
            )

            scores[approach] = {
                "score": score,
                "vehicles": vehicle_count,
                "density": density,
                "waiting_time": round(
                    waiting_time,
                    2
                )
            }

        # ----------------------------------
        # 3. Select highest priority road
        # ----------------------------------

        highest_score = max(
            data["score"]
            for data in scores.values()
        )

        tied_approaches = [
            approach
            for approach, data in scores.items()
            if data["score"] == highest_score
        ]

        # Fair tie-breaking:
        # Prefer the road that has waited longest.

        selected = max(
            tied_approaches,
            key=lambda approach: (
                scores[approach]["waiting_time"],
                -APPROACHES.index(approach)
            )
        )

        selected_data = scores[selected]

        # ----------------------------------
        # 4. Record selected approach
        # ----------------------------------

        self.last_selected = selected

        # ----------------------------------
        # 5. Explain the decision
        # ----------------------------------

        reason = (
            f"{selected} selected with the "
            f"highest priority score. "
            f"{selected_data['vehicles']} vehicles, "
            f"{selected_data['density']} density."
        )

        return {
            "approach": selected,
            "mode": "adaptive",
            "score": selected_data["score"],
            "vehicles": selected_data["vehicles"],
            "density": selected_data["density"],
            "waiting_time": selected_data["waiting_time"],
            "reason": reason
        }

    def mark_served(self, approach):
        """
        Record when an approach actually receives green.
        """

        if approach not in APPROACHES:
            raise ValueError("Invalid approach")

        self.last_served[approach] = time.monotonic()