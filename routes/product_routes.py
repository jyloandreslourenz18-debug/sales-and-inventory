from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for

from services.product_service import (
    PRODUCT_BRANDS,
    ValidationError,
    archive_product,
    create_product,
    get_product,
    list_products,
    unarchive_product,
    update_product,
)

product_bp = Blueprint("products", __name__, url_prefix="/products")


@product_bp.get("/")
def products():
    try:
        page = max(request.args.get("page", 1, type=int) or 1, 1)
        per_page = 20
        show_archived = request.args.get("show_archived") == "1"
        search = request.args.get("q", "")
        brand = request.args.get("brand", "")
        rows = list_products(
            search,
            show_archived,
            brand=brand,
            page=page,
            per_page=per_page,
            archived_only=show_archived,
        )
        total = getattr(rows, "total", len(rows))
        total_pages = max((total + per_page - 1) // per_page, 1)
        page = min(page, total_pages)
        if page != request.args.get("page", 1, type=int):
            rows = list_products(
                search,
                show_archived,
                brand=brand,
                page=page,
                per_page=per_page,
                archived_only=show_archived,
            )
        return render_template(
            "products.html",
            products=rows,
            search=search,
            show_archived=show_archived,
            brand=brand,
            product_brands=PRODUCT_BRANDS,
            page=page,
            total_pages=total_pages,
            total=total,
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
        return redirect(url_for("products.products", show_archived="1"))
    except ValidationError as error:
        flash(str(error), "warning")
    except Exception:
        current_app.logger.exception("Unable to archive product")
        flash("Product could not be archived.", "danger")
    return redirect(url_for("products.products"))


@product_bp.post("/<int:product_id>/unarchive")
def unarchive(product_id):
    try:
        unarchive_product(product_id)
        flash("Product restored and active.", "success")
        return redirect(url_for("products.products"))
    except ValidationError as error:
        flash(str(error), "warning")
    except Exception:
        current_app.logger.exception("Unable to unarchive product")
        flash("Product could not be restored.", "danger")
    return redirect(url_for("products.products", show_archived="1"))
