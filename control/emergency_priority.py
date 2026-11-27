import datetime


class EmergencyPriorityManager:

    def __init__(
        self,
        signal_controller,
        missed_detection_limit=10
    ):
        self.signal_controller = signal_controller
        self.active_event = None
        self.missed_detection_limit = missed_detection_limit
        self.missed_detection_count = 0

    def activate_priority(
        self,
        approach,
        vehicle_type,
        extended_duration=30
    ):
        self.signal_controller.set_manual_override(
            approach,
            extended_duration
        )

        self.active_event = {
            "approach": approach,
            "vehicle_type": vehicle_type,
            "start_time": datetime.datetime.now(),
            "db_event_id": None
        }

        self.missed_detection_count = 0

        print(
            f"[EMERGENCY] Priority activated: "
            f"{approach} - {vehicle_type}"
        )

    def reset_detection_count(self):
        self.missed_detection_count = 0

    def register_missed_detection(self):

        if not self.active_event:
            return False

        self.missed_detection_count += 1

        print(
            f"[EMERGENCY] Missed detection: "
            f"{self.missed_detection_count}/"
            f"{self.missed_detection_limit}"
        )

        return (
            self.missed_detection_count
            >= self.missed_detection_limit
        )

    def clear_priority_if_gone(self, detection):
        """Apply the configured missed-frame grace period to one sample."""
        if not self.active_event:
            return False

        if detection:
            self.reset_detection_count()
            return False

        if self.register_missed_detection():
            self.clear_priority()
            return True
        return False

    def clear_priority(self):

        if not self.active_event:
            return None

        event = self.active_event

        duration = (
            datetime.datetime.now()
            - event["start_time"]
        ).total_seconds()

        print(
            f"[EMERGENCY] Priority ended: "
            f"{event['approach']} "
            f"({duration:.2f} seconds)"
        )

        self.signal_controller.clear_manual_override()

        self.active_event = None
        self.missed_detection_count = 0

        return event
