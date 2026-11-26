import datetime

from flask import Blueprint, render_template, jsonify, request

from reports.report_generator import generate_report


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

        except (TypeError, ValueError):
            return jsonify({
                "error": "Please provide valid start and end dates."
            }), 400

    elif report_type == "weekly":

        start = today - datetime.timedelta(days=7)
        end = today

    elif report_type == "monthly":

        start = today - datetime.timedelta(days=30)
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

    return jsonify(report)