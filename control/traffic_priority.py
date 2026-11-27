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

    def __init__(self, max_wait_seconds=120, vehicle_weight=VEHICLE_WEIGHT):

        self.last_served = {
            approach: time.monotonic()
            for approach in APPROACHES
        }

        self.last_selected = None
        self.max_wait_seconds = max_wait_seconds
        self.vehicle_weight = vehicle_weight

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
            max(0, vehicle_count) * self.vehicle_weight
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
        exclude_approach=None,
        exclude_approaches=None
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

        excluded = set(exclude_approaches or ())
        if exclude_approach is not None:
            excluded.add(exclude_approach)
        eligible_approaches = [
            approach
            for approach in APPROACHES
            if approach not in excluded
        ]

        # Fallback: consider all roads if none are eligible.
        if not eligible_approaches:
            eligible_approaches = [
                approach for approach in APPROACHES
                if approach != exclude_approach
            ] or list(APPROACHES)
            excluded = {exclude_approach} if exclude_approach else set()

        for approach in eligible_approaches:

            # Avoid giving consecutive green signals
            # to the same road when other roads exist.
            if approach in excluded:
                continue

            data = traffic_data.get(
                approach,
                {}
            )

            vehicle_count = max(
                0,
                int(data.get("control_count", data.get("demand_count", data.get("total", 0))))
            )

            measured_density = data.get("density", "Low")
            density = measured_density
            predicted = data.get("predicted_density")
            if predicted in DENSITY_SCORES and DENSITY_SCORES[predicted] > DENSITY_SCORES.get(density, 0):
                density = predicted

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
                "measured_density": measured_density,
                "predicted_density": predicted,
                "waiting_time": round(
                    waiting_time,
                    2
                )
            }

        # ----------------------------------
        # 3. Select highest priority road
        # ----------------------------------

        overdue = [
            approach for approach, data in scores.items()
            if data["waiting_time"] >= self.max_wait_seconds
        ]
        if overdue:
            selected = max(
                overdue,
                key=lambda approach: (
                    scores[approach]["score"],
                    scores[approach]["waiting_time"],
                    -APPROACHES.index(approach)
                )
            )
            selected_data = scores[selected]
            reason = (
                f"{selected} selected from overdue approaches because it exceeded "
                f"the maximum wait threshold. Among overdue approaches it had the "
                f"highest demand priority score. {selected_data['vehicles']} smoothed demand vehicles, "
                f"{selected_data['measured_density']} measured density, "
                f"{selected_data['waiting_time']}s since last service."
            )
            self.last_selected = selected
            return {
                "approach": selected,
                "mode": "fairness",
                "score": selected_data["score"],
                "vehicles": selected_data["vehicles"],
                "density": selected_data["density"],
                "waiting_time": selected_data["waiting_time"],
                "reason": reason
            }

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

        prediction_note = (
            f" Historical forecast raises density to {selected_data['predicted_density']}."
            if selected_data["predicted_density"] in DENSITY_SCORES
            and DENSITY_SCORES[selected_data["predicted_density"]] > DENSITY_SCORES.get(selected_data["measured_density"], 0)
            else ""
        )
        reason = (
            f"{selected} selected with the highest priority score. "
            f"{selected_data['vehicles']} smoothed demand vehicles, "
            f"measured {selected_data['measured_density']} density."
            f"{prediction_note}"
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
