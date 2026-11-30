from config import LOW_STOCK_THRESHOLD
from database import db_cursor
from services.product_service import ValidationError


class PaginatedRows(list):
    def __init__(self, rows, total):
        super().__init__(rows)
        self.total = total


def get_inventory(search="", status="all", page=None, per_page=20):
    conditions = ["p.is_active=1"]
    params = []
    term = search.strip()
    if term:
        conditions.append(
            "(p.product_code LIKE %s OR p.brand LIKE %s OR p.name LIKE %s OR p.category LIKE %s)"
        )
        wildcard = f"%{term}%"
        params.extend((wildcard, wildcard, wildcard, wildcard))
    if status == "low":
        conditions.append("p.quantity_in_stock <= %s")
        params.append(LOW_STOCK_THRESHOLD)
    elif status == "out":
        conditions.append("p.quantity_in_stock = 0")
    elif status == "available":
        conditions.append("p.quantity_in_stock > %s")
        params.append(LOW_STOCK_THRESHOLD)
    where_clause = " AND ".join(conditions)
    with db_cursor() as (_, cursor):
        if page is not None:
            cursor.execute(
                f"SELECT COUNT(*) AS total FROM products p WHERE {where_clause}",
                tuple(params),
            )
            total = cursor.fetchone()["total"]
        else:
            total = None
        cursor.execute(
            f"""SELECT p.product_id, p.product_code, p.brand, p.name, p.category,
                       p.quantity_in_stock,
                       CASE WHEN p.quantity_in_stock=0 THEN 'Out of stock'
                            WHEN p.quantity_in_stock<=%s THEN 'Low stock'
                            ELSE 'Available' END AS stock_status
                FROM products p WHERE {where_clause} ORDER BY p.name, p.brand, p.product_id
                {"LIMIT %s OFFSET %s" if page is not None else ""}""",
            (
                LOW_STOCK_THRESHOLD,
                *params,
                *((per_page, (page - 1) * per_page) if page is not None else ())
            ),
        )
        rows = cursor.fetchall()
        return PaginatedRows(rows, total) if total is not None else rows


def get_inventory_summary():
    with db_cursor() as (_, cursor):
        cursor.execute(
            """SELECT COALESCE(SUM(quantity_in_stock), 0) AS total_stock,
                      COALESCE(SUM(quantity_in_stock <= %s), 0)
                          AS low_stock_count,
                      COALESCE(SUM(quantity_in_stock = 0), 0) AS out_of_stock_count
               FROM products WHERE is_active=1""",
            (LOW_STOCK_THRESHOLD,),
        )
        return cursor.fetchone()


def restock_product(product_id, quantity, notes=""):
    try:
        quantity = int(quantity)
    except (TypeError, ValueError):
        raise ValidationError("Restock quantity must be a positive whole number.")
    if quantity <= 0:
        raise ValidationError("Restock quantity must be a positive whole number.")
    with db_cursor() as (connection, cursor):
        cursor.execute(
            """SELECT quantity_in_stock FROM products
               WHERE product_id=%s AND is_active=1 FOR UPDATE""",
            (product_id,),
        )
        product = cursor.fetchone()
        if product is None:
            raise ValidationError("Product was not found or has been archived.")
        new_quantity = product["quantity_in_stock"] + quantity
        cursor.execute(
            "UPDATE products SET quantity_in_stock=%s WHERE product_id=%s",
            (new_quantity, product_id),
        )
        cursor.execute(
            """INSERT INTO stock_movements
               (product_id, movement_type, quantity, quantity_after, notes)
               VALUES (%s, 'restock', %s, %s, %s)""",
            (product_id, quantity, new_quantity, notes.strip() or None),
        )
        connection.commit()


def get_stock_movements(limit=50):
    with db_cursor() as (_, cursor):
        cursor.execute(
            """SELECT sm.movement_id, sm.movement_type, sm.quantity,
                      sm.quantity_after, sm.notes, sm.created_at,
                      p.product_code, p.brand, p.name
               FROM stock_movements sm
               JOIN products p ON p.product_id=sm.product_id
               ORDER BY sm.created_at DESC, sm.movement_id DESC LIMIT %s""",
            (limit,),
        )
        return cursor.fetchall()
