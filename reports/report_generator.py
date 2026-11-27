from db import db_operations
from evaluation.metrics import count_metrics
from evaluation.signal_replay import compare_policies
from control.system_config import get_config


def generate_report(start_date, end_date, report_type="custom"):

    data = db_operations.get_report_data(
        start_date,
        end_date
    )

    passages = db_operations.get_passage_events(start_date, end_date)
    config = get_config()
    signal_settings = config["signal"]
    signal_replay = compare_policies(
        passages,
        fixed_green_seconds=max(signal_settings["min_green_seconds"],
                                min(20, signal_settings["max_green_seconds"])),
        min_green_seconds=signal_settings["min_green_seconds"],
        max_green_seconds=signal_settings["max_green_seconds"],
        yellow_seconds=signal_settings["yellow_seconds"],
        all_red_seconds=signal_settings["all_red_seconds"],
        max_wait_seconds=signal_settings["max_wait_seconds"],
        green_seconds=signal_settings["green_seconds"],
        density_thresholds=config["density_thresholds"],
        queue_bonus_seconds_per_vehicle=signal_settings["queue_bonus_seconds_per_vehicle"],
    )
    approach_totals = data.get("approach_totals", [])
    busiest = max(approach_totals, key=lambda row: row.get("total", 0), default=None)
    recorded_total = sum(int(row.get("total", 0)) for row in data.get("vehicle_totals", []))
    count_validation = count_metrics(None, None)

    return {
        "report_type": report_type,
        "start_date": str(start_date),
        "end_date": str(end_date),

        "vehicle_totals": data["vehicle_totals"],

        "approach_totals": data["approach_totals"],

        "density_breakdown": data["density_breakdown"],

        "emergency_total": data["emergency_total"],

        "emergency_by_type": data["emergency_by_type"],

        "congestion_total": data["congestion_total"],
        "density_by_approach": data.get("density_by_approach", []),
        "signal_summary": data.get("signal_summary", []),
        "emergency_duration": data.get("emergency_duration", {}),
        "emergency_response": data.get("emergency_response", {}),
        "signal_replay": signal_replay,
        "busiest_approach": busiest,
        "count_validation": count_validation,
        "records_available": data.get("records_available", False),
        "data_notes": {
            "vehicle_totals_source": "tracked line-crossing events",
            "legacy_snapshots_included": False,
            "records_available": data.get("records_available", False),
            "recorded_vehicle_passages": recorded_total,
            "signal_replay": "actual stored passage times; simulated with stated assumptions",
            "vehicle_count_accuracy": "unavailable until manually verified counts are supplied",
            "vision_accuracy": "unavailable until ground-truth annotations are supplied",
            "waiting_time": "replay estimate, not field-measured waiting time",
        }
    }
