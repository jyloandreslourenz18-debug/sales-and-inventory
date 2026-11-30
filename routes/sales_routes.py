from datetime import datetime

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for

from services.product_service import ValidationError, list_products
from services.sales_service import create_sale, get_sale, list_sales

sales_bp = Blueprint("sales", __name__, url_prefix="/sales")


@sales_bp.route("/", methods=["GET", "POST"])
def new_sale():
    amount_received = (
        request.form.get("amount_received", "")
        if request.method == "POST"
        else ""
    )
    if request.method == "POST":
        products = request.form.getlist("product_id")
        quantities = request.form.getlist("quantity")
        if len(products) != len(quantities):
            flash("Sale item data was incomplete. Please review the form.", "danger")
        else:
            try:
                sale_id = create_sale(
                    [
                        {"product_id": product_id, "quantity": quantity}
                        for product_id, quantity in zip(products, quantities)
                    ],
                    amount_received,
                )
                flash(f"Sale #{sale_id} completed.", "success")
                return redirect(url_for("sales.receipt", sale_id=sale_id))
            except ValidationError as error:
                flash(str(error), "danger")
            except Exception:
                current_app.logger.exception("Unable to process sale")
                flash("Sale could not be completed. No stock was deducted; check the database and retry.", "danger")
    try:
        products = list_products(sellable_only=True)
        return render_template(
            "sales.html",
            products=products,
            amount_received=amount_received,
        )
    except Exception:
        current_app.logger.exception("Unable to load sales form")
        return render_template("error.html", message="Sales form could not be loaded. Verify the database schema."), 503


@sales_bp.get("/history")
def history():
    try:
        start_date = request.args.get("start_date", "")
        end_date = request.args.get("end_date", "")
        for value in (start_date, end_date):
            if value:
                datetime.strptime(value, "%Y-%m-%d")
        if start_date and end_date and end_date < start_date:
            raise ValueError("End date must be on or after the start date.")
        sales = list_sales(
            search=request.args.get("q", ""),
            start_date=start_date,
            end_date=end_date,
        )
        return render_template(
            "sales_history.html",
            sales=sales,
            search=request.args.get("q", ""),
            start_date=request.args.get("start_date", ""),
            end_date=request.args.get("end_date", ""),
        )
    except ValueError as error:
        return render_template("error.html", message=str(error)), 400
    except Exception:
        current_app.logger.exception("Unable to load sales history")
        return render_template("error.html", message="Sales history could not be loaded."), 503


@sales_bp.get("/<int:sale_id>")
def receipt(sale_id):
    try:
        sale = get_sale(sale_id)
        if sale is None:
            return render_template("error.html", message="That sales transaction was not found."), 404
        return render_template("receipt.html", sale=sale)
    except Exception:
        current_app.logger.exception("Unable to load receipt")
        return render_template("error.html", message="The receipt could not be loaded."), 503
