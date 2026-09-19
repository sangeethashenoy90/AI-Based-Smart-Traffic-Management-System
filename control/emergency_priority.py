import datetime


class EmergencyPriorityManager:
    def __init__(self, signal_controller):
        self.signal_controller = signal_controller
        self.active_event = None

    def activate_priority(
        self,
        approach,
        vehicle_type,
        extended_duration=30
    ):
        """
        Give priority to the approach containing
        the emergency vehicle.
        """

        self.signal_controller.set_manual_override(
            approach,
            extended_duration
        )

        self.active_event = {
            "approach": approach,
            "vehicle_type": vehicle_type,
            "start_time": datetime.datetime.now()
        }

        print(
            f"[EMERGENCY] Priority activated for "
            f"{approach} ({vehicle_type})"
        )

    def clear_priority_if_gone(self, detection):
        """
        Restore normal automatic signal control
        when the emergency vehicle is no longer detected.
        """

        if self.active_event and detection is None:

            event = self.active_event
            end_time = datetime.datetime.now()

            duration = (
                end_time - event["start_time"]
            ).seconds

            print(
                f"[EMERGENCY] Priority ended for "
                f"{event['approach']} "
                f"(duration: {duration}s)"
            )

            self.signal_controller.clear_manual_override()

            self.active_event = None