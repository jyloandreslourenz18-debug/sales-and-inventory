from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for

from services.inventory_service import (
    get_inventory,
    get_inventory_summary,
    get_stock_movements,
    restock_product,
)
from services.product_service import ValidationError, list_products

inventory_bp = Blueprint("inventory", __name__, url_prefix="/inventory")


@inventory_bp.get("/")
def inventory():
    try:
        status = request.args.get("status", "all")
        if status not in {"all", "low", "out", "available"}:
            status = "all"
        return render_template(
            "inventory.html",
            products=get_inventory(request.args.get("q", ""), status),
            summary=get_inventory_summary(),
            movements=get_stock_movements(),
            active_products=list_products(),
            search=request.args.get("q", ""),
            status=status,
        )
    except Exception:
        current_app.logger.exception("Unable to load inventory")
        return render_template("error.html", message="Inventory could not be loaded. Verify the database schema."), 503


@inventory_bp.post("/restock")
def restock():
    try:
        restock_product(
            request.form.get("product_id"),
            request.form.get("quantity"),
            request.form.get("notes", ""),
        )
        flash("Stock restocked successfully.", "success")
    except ValidationError as error:
        flash(str(error), "danger")
    except Exception:
        current_app.logger.exception("Unable to restock product")
        flash("Stock could not be updated. Check the database connection and try again.", "danger")
    return redirect(url_for("inventory.inventory"))
