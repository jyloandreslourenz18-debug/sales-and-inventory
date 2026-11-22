import calendar
from datetime import date, datetime

from flask import Blueprint, current_app, render_template, request

from services.report_service import best_sellers, current_inventory, sales_report

report_bp = Blueprint("reports", __name__, url_prefix="/reports")


def _parse_date(value, field_name):
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        raise ValueError(f"Enter a valid {field_name} date.")


@report_bp.get("/")
def reports():
    report_type = request.args.get("type", "daily")
    if report_type not in {"daily", "monthly", "inventory", "low_stock"}:
        report_type = "daily"
    today = date.today()
    start_text = request.args.get("start_date", today.isoformat())
    end_text = request.args.get("end_date", today.isoformat())
    month_text = request.args.get("month", today.strftime("%Y-%m"))
    try:
        if report_type == "inventory":
            rows = current_inventory()
            return render_template(
                "reports.html", report_type=report_type, rows=rows, start_date=start_text,
                end_date=end_text, month=month_text, summary=None, best_sellers=[],
            )
        if report_type == "low_stock":
            rows = current_inventory(low_stock=True)
            return render_template(
                "reports.html", report_type=report_type, rows=rows, start_date=start_text,
                end_date=end_text, month=month_text, summary=None, best_sellers=[],
            )
        if report_type == "monthly":
            try:
                year, month = (int(value) for value in month_text.split("-", maxsplit=1))
                first = date(year, month, 1)
            except (ValueError, TypeError):
                raise ValueError("Choose a valid reporting month.")
            start, end = first.isoformat(), date(year, month, calendar.monthrange(year, month)[1]).isoformat()
        else:
            start = _parse_date(start_text, "start")
            end = _parse_date(end_text, "end")
            if end < start:
                raise ValueError("End date must be on or after the start date.")
            start, end = start.isoformat(), end.isoformat()
        summary, rows = sales_report(start, end)
        return render_template(
            "reports.html",
            report_type=report_type,
            rows=rows,
            summary=summary,
            best_sellers=best_sellers(start, end),
            start_date=start,
            end_date=end,
            month=month_text,
        )
    except ValueError as error:
        return render_template(
            "reports.html", report_type=report_type, rows=[], summary=None,
            best_sellers=[], start_date=start_text, end_date=end_text,
            month=month_text, error=str(error),
        ), 400
    except Exception:
        current_app.logger.exception("Unable to generate report")
        return render_template(
            "error.html", message="The report could not be generated. Verify the database connection and schema."
        ), 503
