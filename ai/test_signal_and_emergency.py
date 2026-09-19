from ai.density_calculator import calculate_density

from control.signal_controller import SignalController

from ai.emergency_detector import (
    detect_emergency_vehicle,
    trigger_simulated_emergency,
    clear_simulated_emergency
)

from control.emergency_priority import EmergencyPriorityManager


# Create the signal controller
signal_controller = SignalController()

# Create the emergency priority manager
emergency_manager = EmergencyPriorityManager(
    signal_controller
)


# --------------------------------------------------
# TEST 1: Normal adaptive signal decision
# --------------------------------------------------

density_level, total = calculate_density({
    "car": 5,
    "bus": 1
})

decision = signal_controller.decide_signal(
    "Approach A",
    density_level
)

print("Normal decision:", decision)


# --------------------------------------------------
# TEST 2: Simulate an ambulance
# --------------------------------------------------

trigger_simulated_emergency(
    "ambulance",
    "Approach B"
)

detection = detect_emergency_vehicle()

if detection:
    emergency_manager.activate_priority(
        detection["approach"],
        detection["vehicle_type"]
    )


decision_during_emergency = signal_controller.decide_signal(
    "Approach A",
    density_level
)

print(
    "Decision during emergency:",
    decision_during_emergency
)


# --------------------------------------------------
# TEST 3: Emergency vehicle clears
# --------------------------------------------------

clear_simulated_emergency()

detection = detect_emergency_vehicle()

emergency_manager.clear_priority_if_gone(
    detection
)


decision_after = signal_controller.decide_signal(
    "Approach A",
    density_level
)

print(
    "Decision after emergency clears:",
    decision_after
)