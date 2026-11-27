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

    if report_type == "weekly":

        start = today - datetime.timedelta(
            days=7
        )

    elif report_type == "monthly":

        start = today - datetime.timedelta(
            days=30
        )

    else:

        start = today

    report = generate_report(
        start,
        today,
        report_type
    )

    return jsonify(report)