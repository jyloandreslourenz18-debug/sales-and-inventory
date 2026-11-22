from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for

from services.product_service import (
    PRODUCT_BRANDS,
    ValidationError,
    archive_product,
    create_product,
    get_product,
    list_products,
    update_product,
)

product_bp = Blueprint("products", __name__, url_prefix="/products")


@product_bp.get("/")
def products():
    try:
        rows = list_products(
            request.args.get("q", ""),
            request.args.get("show_archived") == "1",
            brand=request.args.get("brand", ""),
        )
        return render_template(
            "products.html",
            products=rows,
            search=request.args.get("q", ""),
            show_archived=request.args.get("show_archived") == "1",
            brand=request.args.get("brand", ""),
            product_brands=PRODUCT_BRANDS,
        )
    except Exception:
        current_app.logger.exception("Unable to load products")
        return render_template("error.html", message="Products could not be loaded. Verify the database schema."), 503


@product_bp.route("/new", methods=["GET", "POST"])
def new_product():
    if request.method == "POST":
        try:
            create_product(request.form)
            flash("Product added.", "success")
            return redirect(url_for("products.products"))
        except ValidationError as error:
            flash(str(error), "danger")
        except Exception:
            current_app.logger.exception("Unable to create product")
            flash("Product could not be saved. Check the database connection and try again.", "danger")
    return render_template(
        "product_form.html",
        product=None,
        page_title="Add product",
        product_brands=PRODUCT_BRANDS,
    )


@product_bp.route("/<int:product_id>/edit", methods=["GET", "POST"])
def edit_product(product_id):
    product = None
    try:
        product = get_product(product_id)
        if product is None or not product["is_active"]:
            flash("Product was not found or has been archived.", "warning")
            return redirect(url_for("products.products"))
        if request.method == "POST":
            update_product(product_id, request.form)
            flash("Product updated.", "success")
            return redirect(url_for("products.products"))
    except ValidationError as error:
        flash(str(error), "danger")
    except Exception:
        current_app.logger.exception("Unable to update product")
        flash("Product could not be updated. Check the database connection and try again.", "danger")
    return render_template(
        "product_form.html",
        product=product,
        page_title="Edit product",
        product_brands=PRODUCT_BRANDS,
    )


@product_bp.post("/<int:product_id>/archive")
def archive(product_id):
    try:
        archive_product(product_id)
        flash("Product archived. Historical sales records are preserved.", "success")
    except ValidationError as error:
        flash(str(error), "warning")
    except Exception:
        current_app.logger.exception("Unable to archive product")
        flash("Product could not be archived.", "danger")
    return redirect(url_for("products.products"))
