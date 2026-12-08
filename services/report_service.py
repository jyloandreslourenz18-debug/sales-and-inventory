from config import LOW_STOCK_THRESHOLD
from database import db_cursor


def current_inventory(low_stock=False):
    stock_filter = ""
    if low_stock:
        stock_filter = "AND quantity_in_stock <= %s"
    with db_cursor() as (_, cursor):
        cursor.execute(
            f"""SELECT product_code, brand, name, category, quantity_in_stock,
                       CASE WHEN quantity_in_stock=0 THEN 'Out of stock'
                            WHEN quantity_in_stock<=%s THEN 'Low stock'
                            ELSE 'Available' END AS stock_status
                FROM products WHERE is_active=1 {stock_filter}
                ORDER BY quantity_in_stock ASC, name""",
            (LOW_STOCK_THRESHOLD, LOW_STOCK_THRESHOLD)
            if low_stock
            else (LOW_STOCK_THRESHOLD,),
        )
        return cursor.fetchall()


def sales_report(start_date, end_date):
    with db_cursor() as (_, cursor):
        cursor.execute(
            """SELECT COUNT(*) AS transaction_count,
                      COALESCE(SUM(s.total_amount), 0) AS total_sales
               FROM sales s
               WHERE s.status='completed'
                 AND s.sale_datetime >= %s
                 AND s.sale_datetime < DATE_ADD(%s, INTERVAL 1 DAY)""",
            (f"{start_date} 00:00:00", end_date),
        )
        summary = cursor.fetchone()
        cursor.execute(
            """SELECT s.sale_id, s.sale_datetime, s.total_amount,
                      COUNT(si.sale_item_id) AS item_count,
                      GROUP_CONCAT(
                          CONCAT(p.product_code, ' - ', p.name)
                          ORDER BY p.product_code SEPARATOR ' | '
                      ) AS products_sold
               FROM sales s LEFT JOIN sale_items si ON si.sale_id=s.sale_id
               LEFT JOIN products p ON p.product_id=si.product_id
               WHERE s.status='completed'
                 AND s.sale_datetime >= %s
                 AND s.sale_datetime < DATE_ADD(%s, INTERVAL 1 DAY)
               GROUP BY s.sale_id, s.sale_datetime, s.total_amount
               ORDER BY s.sale_datetime""",
            (f"{start_date} 00:00:00", end_date),
        )
        rows = cursor.fetchall()
        return summary, rows


def best_sellers(start_date, end_date, limit=10):
    with db_cursor() as (_, cursor):
        cursor.execute(
            """SELECT p.product_code, p.brand, p.name, SUM(si.quantity) AS quantity_sold,
                      SUM(si.line_subtotal) AS sales_amount
               FROM sale_items si
               JOIN sales s ON s.sale_id=si.sale_id
               JOIN products p ON p.product_id=si.product_id
               WHERE s.status='completed'
                 AND s.sale_datetime >= %s
                 AND s.sale_datetime < DATE_ADD(%s, INTERVAL 1 DAY)
               GROUP BY p.product_id, p.product_code, p.brand, p.name
               ORDER BY quantity_sold DESC, sales_amount DESC
               LIMIT %s""",
            (f"{start_date} 00:00:00", end_date, limit),
        )
        return cursor.fetchall()
