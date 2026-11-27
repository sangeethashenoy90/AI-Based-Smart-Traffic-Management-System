import datetime
import csv
import io

from flask import Blueprint, render_template, jsonify, request, Response

from reports.report_generator import generate_report
from reports.pdf_export import build_pdf


report_bp = Blueprint("report", __name__)


@report_bp.route("/reports")
def reports_page():
    return render_template("reports.html")


@report_bp.route("/api/report")
def api_report():

    report_type = request.args.get(
        "type",
        "daily"
    )

    today = datetime.date.today()

    if report_type == "custom":

        try:
            start = datetime.date.fromisoformat(
                request.args.get("start")
            )

            end = datetime.date.fromisoformat(
                request.args.get("end")
            )

            if start > end:
                return jsonify({
                    "error": "Start date cannot be after end date."
                }), 400
            if (end - start).days > 366:
                return jsonify({"error": "Custom reports are limited to 367 calendar days."}), 400

        except (TypeError, ValueError):
            return jsonify({
                "error": "Please provide valid start and end dates."
            }), 400

    elif report_type == "weekly":

        start = today - datetime.timedelta(days=6)
        end = today

    elif report_type == "monthly":

        start = today - datetime.timedelta(days=29)
        end = today

    else:

        report_type = "daily"
        start = today
        end = today

    report = generate_report(
        start,
        end,
        report_type
    )

    export_format = request.args.get("format", "json").lower()
    if export_format == "csv":
        return _csv_response(report)
    if export_format == "pdf":
        return Response(build_pdf(_report_lines(report)), mimetype="application/pdf",
                        headers={"Content-Disposition": f"attachment; filename=traffic_report_{start}_{end}.pdf"})
    if export_format != "json":
        return jsonify({"error": "Format must be json, csv, or pdf."}), 400

    return jsonify(report)


def _csv_response(report):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)

    def row(*values):
        safe = []
        for value in values:
            text = "" if value is None else str(value)
            if text[:1] in ("=", "+", "-", "@", "\t", "\r"):
                text = "'" + text
            safe.append(text)
        writer.writerow(safe)

    row("Traffic system report", report["report_type"], report["start_date"], report["end_date"])
    row("Data available", report.get("records_available", False))
    row("Vehicle type", "Tracked passage count")
    for item in report.get("vehicle_totals", []): row(item.get("vehicle_type"), item.get("total"))
    row("Approach", "Tracked passage count")
    for item in report.get("approach_totals", []): row(item.get("approach"), item.get("total"))
    row("Density", "Recorded samples")
    for item in report.get("density_breakdown", []): row(item.get("density_level"), item.get("occurrences"))
    row("Approach", "Density", "Average vehicles", "Samples")
    for item in report.get("density_by_approach", []):
        row(item.get("approach"), item.get("density_level"), item.get("avg_vehicles"), item.get("samples"))
    row("Signal approach", "Mode", "Phases", "Average green seconds")
    for item in report.get("signal_summary", []):
        row(item.get("approach"), item.get("mode"), item.get("phases"), item.get("avg_green_seconds"))
    row("Emergency type", "Detections")
    for item in report.get("emergency_by_type", []): row(item.get("vehicle_type"), item.get("total"))
    row("Emergency detections", report.get("emergency_total"))
    row("Congestion alerts", report.get("congestion_total"))
    emergency_response = report.get("emergency_response", {})
    row("Linked emergency response events", emergency_response.get("linked_events"))
    row("Mean detection to priority seconds", emergency_response.get("avg_detection_to_priority_seconds"))
    row("Max detection to priority seconds", emergency_response.get("max_detection_to_priority_seconds"))
    duration = report.get("emergency_duration", {})
    row("Completed priority events", duration.get("completed_events"))
    row("Mean priority duration seconds", duration.get("avg_duration_seconds"))
    row("Count accuracy status", report.get("count_validation", {}).get("status", "unavailable"))
    for scope, replay in (("Fixed replay", report.get("signal_replay", {}).get("fixed", {})),
                          ("Adaptive replay", report.get("signal_replay", {}).get("adaptive", {}))):
        row(scope, replay.get("status"), replay.get("average_wait_seconds"), replay.get("throughput_vehicles_per_hour"))
        for approach, values in replay.get("approaches", {}).items():
            row(scope, approach, values.get("average_wait_seconds"), values.get("vehicles_served"))
    response = Response("\ufeff" + stream.getvalue(), mimetype="text/csv; charset=utf-8")
    response.headers["Content-Disposition"] = (
        f"attachment; filename=traffic_report_{report['start_date']}_{report['end_date']}.csv"
    )
    return response


def _report_lines(report):
    lines = [
        "AI-Based Smart Traffic Management - Database Report",
        f"Period: {report['start_date']} through {report['end_date']} ({report['report_type']})",
        f"Database records available: {'Yes' if report.get('records_available') else 'No'}",
        f"Recorded vehicle passages: {report.get('data_notes', {}).get('recorded_vehicle_passages', 0)}",
        f"Emergency detections: {report.get('emergency_total', 0)}",
        f"Congestion alerts: {report.get('congestion_total', 0)}",
        "", "VEHICLE TOTALS (tracked line crossings)",
    ]
    lines.extend(f"{item.get('vehicle_type')}: {item.get('total')}" for item in report.get("vehicle_totals", []))
    lines.extend(["", "APPROACH TOTALS"])
    lines.extend(f"{item.get('approach')}: {item.get('total')}" for item in report.get("approach_totals", []))
    lines.extend(["", "DENSITY SAMPLE COUNTS"])
    lines.extend(f"{item.get('density_level')}: {item.get('occurrences')}" for item in report.get("density_breakdown", []))
    lines.extend(["", "APPROACH DENSITY"])
    lines.extend(f"{item.get('approach')} {item.get('density_level')}: {item.get('avg_vehicles')} average across {item.get('samples')} samples"
                 for item in report.get("density_by_approach", []))
    lines.extend(["", "SIGNAL TIMING RECORDS"])
    lines.extend(f"{item.get('approach')} {item.get('mode')}: {item.get('phases')} phases, {item.get('avg_green_seconds')}s average green"
                 for item in report.get("signal_summary", []))
    lines.extend(["", "SIGNAL REPLAY (simulated from recorded arrivals; not field waiting time)"])
    replay = report.get("signal_replay", {})
    lines.append(f"Replay status: {replay.get('status', 'unavailable')}")
    lines.append(f"Waiting-time change, adaptive vs fixed: {replay.get('waiting_time_improvement_percent', 'unavailable')}%")
    for mode in ("fixed", "adaptive"):
        result = replay.get(mode, {})
        lines.append(f"{mode.title()}: mean wait {result.get('average_wait_seconds', 'unavailable')}s; throughput {result.get('throughput_vehicles_per_hour', 'unavailable')}/hour")
        for approach, values in result.get("approaches", {}).items():
            lines.append(f"  {approach}: mean wait {values.get('average_wait_seconds', 'unavailable')}s; served {values.get('vehicles_served', 0)}")
    lines.extend(["", "EMERGENCY RESPONSE"])
    response = report.get("emergency_response", {})
    lines.append(f"Linked detection-to-priority events: {response.get('linked_events', 0)}")
    lines.append(f"Average detection-to-priority: {response.get('avg_detection_to_priority_seconds', 'unavailable')}s")
    lines.append(f"Maximum detection-to-priority: {response.get('max_detection_to_priority_seconds', 'unavailable')}s")
    duration = report.get("emergency_duration", {})
    lines.append(f"Completed priority events: {duration.get('completed_events', 0)}; mean priority duration: {duration.get('avg_duration_seconds', 'unavailable')}s")
    lines.extend(["", "ACCURACY VALIDATION"])
    lines.append("Vision precision/recall/F1/mAP: unavailable until ground-truth labels are evaluated.")
    lines.append("Count accuracy: unavailable until manually verified counts are supplied.")
    lines.extend(["", "No physical traffic signal hardware control is represented by this report."])
    return lines
