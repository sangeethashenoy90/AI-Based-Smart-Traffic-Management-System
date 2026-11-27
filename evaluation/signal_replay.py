"""Compare signal policies by replaying actual stored vehicle passages.

This is an explicitly labeled software replay, not a field measurement or a
claim about hardware. Its clearance and discharge assumptions are returned.
"""

from collections import defaultdict, deque
from datetime import timedelta
from math import ceil

from control.signal_controller import SignalController
from control.traffic_priority import DENSITY_SCORES, MAX_WAITING_BONUS, VEHICLE_WEIGHT

APPROACHES = ("North", "South", "East", "West")


def replay_signal_policy(passages, policy, *, fixed_green_seconds=20,
                         min_green_seconds=10, max_green_seconds=45,
                         yellow_seconds=3, all_red_seconds=1,
                         vehicles_per_green_second=0.25,
                         max_wait_seconds=120, green_seconds=None,
                         density_thresholds=None, queue_bonus_seconds_per_vehicle=1):
    if policy not in ("fixed", "adaptive"):
        raise ValueError("policy must be fixed or adaptive")
    if min_green_seconds < 1 or max_green_seconds < min_green_seconds:
        raise ValueError("green-time limits must be positive and ordered")
    if fixed_green_seconds < min_green_seconds or fixed_green_seconds > max_green_seconds:
        raise ValueError("fixed green time must respect the configured green-time bounds")
    if yellow_seconds < 0 or all_red_seconds < 0:
        raise ValueError("clearance times cannot be negative")
    if not passages:
        return {"status": "unavailable", "reason": "No stored passage records in the selected period."}
    if vehicles_per_green_second <= 0:
        raise ValueError("vehicles_per_green_second must be positive")
    arrivals = defaultdict(deque)
    for row in passages:
        approach = row["approach"]
        if approach not in APPROACHES:
            continue
        arrivals[approach].append(row["crossed_at"])
    if not any(arrivals.values()):
        return {"status": "unavailable", "reason": "No valid four-approach passage records."}
    start = min(times[0] for times in arrivals.values() if times)
    end = max(times[-1] for times in arrivals.values() if times)
    source_count = sum(len(times) for times in arrivals.values())
    for approach in APPROACHES:
        arrivals[approach] = deque(sorted(arrivals[approach]))

    green_seconds = green_seconds or {"Low": 15, "Medium": 25, "High": 40}
    density_thresholds = density_thresholds or {"low_max": 3, "medium_max": 7}
    signal_controller = SignalController()

    def adaptive_green(approach):
        count = len(queues[approach])
        density = ("Low" if count <= density_thresholds["low_max"] else
                   "Medium" if count <= density_thresholds["medium_max"] else "High")
        return signal_controller.calculate_green_duration(
            density, vehicle_count=count,
            settings={"min_green_seconds": min_green_seconds,
                      "max_green_seconds": max_green_seconds,
                      "green_seconds": green_seconds,
                      "queue_bonus_seconds_per_vehicle": queue_bonus_seconds_per_vehicle},
            density_thresholds=density_thresholds,
        )

    queues = {approach: deque() for approach in APPROACHES}
    waited = {approach: 0 for approach in APPROACHES}
    served_counts = {approach: 0 for approach in APPROACHES}
    total_wait = {approach: 0.0 for approach in APPROACHES}
    max_queue = {approach: 0 for approach in APPROACHES}
    service_credit = {approach: 0.0 for approach in APPROACHES}
    current = 0
    tick = 0
    phase = "green"
    green_left = fixed_green_seconds if policy == "fixed" else adaptive_green(APPROACHES[current])
    clear_left = 0
    simulation_limit = int((end - start).total_seconds()) + ceil(source_count / vehicles_per_green_second) * 8 + 3600
    max_ticks = max(1, simulation_limit)
    while tick <= max_ticks:
        now = start + timedelta(seconds=tick)
        for approach in APPROACHES:
            times = arrivals[approach]
            while times and times[0] <= now:
                queues[approach].append(times.popleft())
            max_queue[approach] = max(max_queue[approach], len(queues[approach]))

        if phase == "green":
            active = APPROACHES[current]
            service_credit[active] += vehicles_per_green_second
            while queues[active] and service_credit[active] >= 1:
                arrival = queues[active].popleft()
                total_wait[active] += max(0.0, (now - arrival).total_seconds())
                served_counts[active] += 1
                service_credit[active] -= 1
            waited[active] = 0
            if green_left <= 1:
                phase = "yellow" if yellow_seconds else "all_red"
                clear_left = yellow_seconds or all_red_seconds
                if yellow_seconds == 0:
                    phase = "all_red"
            else:
                green_left -= 1
        else:
            clear_left -= 1
            if clear_left <= 0:
                if phase == "yellow" and all_red_seconds:
                    phase = "all_red"
                    clear_left = all_red_seconds
                else:
                    if policy == "fixed":
                        current = (current + 1) % len(APPROACHES)
                        green_left = fixed_green_seconds
                    else:
                        pending = [approach for approach in APPROACHES if queues[approach]]
                        if pending:
                            def score(approach):
                                count = len(queues[approach])
                                density = ("Low" if count <= density_thresholds["low_max"] else
                                           "Medium" if count <= density_thresholds["medium_max"] else "High")
                                return count * VEHICLE_WEIGHT + DENSITY_SCORES[density] + min(waited[approach] / 3, MAX_WAITING_BONUS)
                            overdue = [approach for approach in pending if waited[approach] >= max_wait_seconds]
                            selected = max(overdue, key=lambda item: (waited[item], -APPROACHES.index(item))) if overdue else max(
                                pending, key=lambda item: (score(item), waited[item], -APPROACHES.index(item)))
                            current = APPROACHES.index(selected)
                        else:
                            current = (current + 1) % len(APPROACHES)
                        green_left = adaptive_green(APPROACHES[current])
                    phase = "green"
        for approach in APPROACHES:
            if approach != APPROACHES[current] or phase != "green":
                waited[approach] += 1
        if tick > (end - start).total_seconds() and not any(arrivals.values()) and not any(queues.values()):
            break
        tick += 1
    else:
        raise RuntimeError("Signal replay exceeded its safety limit before queues cleared.")

    count = sum(served_counts.values())
    waits = {
        approach: {
            "vehicles_served": served_counts[approach],
            "average_wait_seconds": round(total_wait[approach] / served_counts[approach], 2)
                if served_counts[approach] else None,
            "max_queue_length": max_queue[approach],
        }
        for approach in APPROACHES
    }
    measured_waits = [row["average_wait_seconds"] for row in waits.values()
                      if row["average_wait_seconds"] is not None]
    return {
        "status": "measured_replay", "policy": policy,
        "source_records": source_count,
        "replay_duration_seconds": tick,
        "total_vehicles": count, "throughput_vehicles_per_hour": round(count * 3600 / tick, 2) if tick else None,
        "average_wait_seconds": round(sum(total_wait.values()) / count, 2) if count else 0,
        "approaches": waits,
        "assumptions": {
            "vehicle_passages": "actual stored MySQL line-crossing records",
            "service_rate_vehicles_per_green_second": vehicles_per_green_second,
            "yellow_seconds": yellow_seconds, "all_red_seconds": all_red_seconds,
            "fixed_green_seconds": fixed_green_seconds,
            "adaptive_green_limits_seconds": [min_green_seconds, max_green_seconds],
            "interpretation": "Simulated replay estimate; not observed field waiting time.",
        },
    }


def compare_policies(passages, **settings):
    fixed = replay_signal_policy(passages, "fixed", **settings)
    adaptive = replay_signal_policy(passages, "adaptive", **settings)
    if fixed.get("status") != "measured_replay" or adaptive.get("status") != "measured_replay":
        return {"status": "unavailable", "fixed": fixed, "adaptive": adaptive,
                "waiting_time_improvement_percent": None}
    fixed_wait, adaptive_wait = fixed["average_wait_seconds"], adaptive["average_wait_seconds"]
    improvement = ((fixed_wait - adaptive_wait) / fixed_wait * 100) if fixed_wait else None
    return {
        "status": "measured_replay", "fixed": fixed, "adaptive": adaptive,
        "waiting_time_improvement_percent": round(improvement, 2) if improvement is not None else None,
        "note": "Improvement is a replay estimate from actual stored arrivals under stated assumptions.",
    }
