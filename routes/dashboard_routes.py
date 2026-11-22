from flask import Blueprint, current_app, render_template

from config import LOW_STOCK_THRESHOLD
from database import db_cursor
from services.inventory_service import get_inventory

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.get("/")
def dashboard():
    try:
        with db_cursor() as (_, cursor):
            cursor.execute(
                """SELECT COUNT(*) AS total_products,
                          COALESCE(SUM(quantity_in_stock), 0) AS total_stock,
                          COALESCE(SUM(quantity_in_stock <= %s), 0) AS low_stock
                   FROM products WHERE is_active=1""",
                (LOW_STOCK_THRESHOLD,),
            )
            inventory = cursor.fetchone()
            cursor.execute(
                """SELECT COALESCE(SUM(total_amount), 0) AS total_sales
                   FROM sales WHERE status='completed' AND DATE(sale_datetime)=CURDATE()"""
            )
            today = cursor.fetchone()["total_sales"]
            cursor.execute(
                """SELECT COALESCE(SUM(total_amount), 0) AS total_sales
                   FROM sales WHERE status='completed'
                     AND YEAR(sale_datetime)=YEAR(CURDATE())
                     AND MONTH(sale_datetime)=MONTH(CURDATE())"""
            )
            month = cursor.fetchone()["total_sales"]
            cursor.execute(
                """SELECT s.sale_id, s.sale_datetime, s.total_amount,
                          COUNT(si.sale_item_id) AS item_count
                   FROM sales s LEFT JOIN sale_items si ON si.sale_id=s.sale_id
                   WHERE s.status='completed'
                   GROUP BY s.sale_id, s.sale_datetime, s.total_amount
                   ORDER BY s.sale_datetime DESC LIMIT 6"""
            )
            recent_sales = cursor.fetchall()
        low_stock = get_inventory(status="low")
        return render_template(
            "dashboard.html",
            inventory=inventory,
            sales_today=today,
            sales_month=month,
            recent_sales=recent_sales,
            low_stock=low_stock[:6],
        )
    except Exception:
        current_app.logger.exception("Unable to load dashboard data")
        return render_template(
            "error.html", message="Dashboard data could not be loaded. Verify the MySQL connection and schema."
        ), 503
