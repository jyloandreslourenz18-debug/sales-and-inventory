from decimal import Decimal, InvalidOperation
from uuid import uuid4

import mysql.connector

from config import LOW_STOCK_THRESHOLD
from database import db_cursor


class ValidationError(ValueError):
    pass


PRODUCT_BRANDS = ("Black", "Black Elite", "Mamba", "Other")


class PaginatedRows(list):
    def __init__(self, rows, total):
        super().__init__(rows)
        self.total = total


def _product_values(form):
    brand = form.get("brand", "").strip()
    name = form.get("name", "").strip()
    category = form.get("category", "").strip()
    description = form.get("description", "").strip()
    try:
        price = Decimal(form.get("unit_price", "").strip()).quantize(Decimal("0.01"))
        stock = int(form.get("quantity_in_stock", ""))
    except (InvalidOperation, ValueError):
        raise ValidationError("Enter a valid price and whole-number stock values.")
    if not name or not category:
        raise ValidationError("Product name and category are required.")
    if brand not in PRODUCT_BRANDS:
        raise ValidationError("Choose a valid product brand.")
    if not price.is_finite() or price < 0 or price > Decimal("99999999.99"):
        raise ValidationError("Unit price must be between 0 and 99,999,999.99.")
    if stock < 0:
        raise ValidationError("Stock cannot be negative.")
    return brand, name, category, description, price, stock


def _generated_product_code(cursor, product_id):
    base_code = f"PROD-{product_id:06d}"
    code = base_code
    suffix = 2
    while True:
        cursor.execute("SELECT 1 FROM products WHERE product_code=%s", (code,))
        if cursor.fetchone() is None:
            return code
        code = f"{base_code}-{suffix}"
        suffix += 1


def list_products(
    search="",
    include_archived=False,
    brand="",
    sellable_only=False,
    page=None,
    per_page=20,
    archived_only=False,
):
    query = """
        SELECT product_id, product_code, brand, name, category, description, unit_price,
               quantity_in_stock, is_active, created_at
        FROM products
        WHERE (%s = 1 OR is_active = 1)
          AND (%s = '' OR product_code LIKE %s OR brand LIKE %s OR name LIKE %s OR category LIKE %s)
          AND (%s = '' OR brand = %s)
          AND (%s = 0 OR is_active = 0)
          AND (%s = 0 OR (unit_price > 0 AND quantity_in_stock > 0))
        ORDER BY name, brand, product_id
    """
    term = f"%{search.strip()}%"
    with db_cursor() as (_, cursor):
        if page is not None:
            count_query = """
                SELECT COUNT(*) AS total
                FROM products
                WHERE (%s = 1 OR is_active = 1)
                  AND (%s = '' OR product_code LIKE %s OR brand LIKE %s OR name LIKE %s OR category LIKE %s)
                  AND (%s = '' OR brand = %s)
                  AND (%s = 0 OR is_active = 0)
                  AND (%s = 0 OR (unit_price > 0 AND quantity_in_stock > 0))
            """
            cursor.execute(
                count_query,
                (
                    int(include_archived),
                    search.strip(),
                    term,
                    term,
                    term,
                    term,
                    brand,
                    brand,
                    int(archived_only),
                    int(sellable_only),
                ),
            )
            total = cursor.fetchone()["total"]
            query += " LIMIT %s OFFSET %s"
            params = (
                int(include_archived),
                search.strip(),
                term,
                term,
                term,
                term,
                brand,
                brand,
                int(archived_only),
                int(sellable_only),
                per_page,
                (page - 1) * per_page,
            )
        else:
            total = None
            params = (
                int(include_archived),
                search.strip(),
                term,
                term,
                term,
                term,
                brand,
                brand,
                int(archived_only),
                int(sellable_only),
            )
        cursor.execute(
            query,
            params,
        )
        rows = cursor.fetchall()
        return PaginatedRows(rows, total) if total is not None else rows


def get_product(product_id):
    with db_cursor() as (_, cursor):
        cursor.execute("SELECT * FROM products WHERE product_id = %s", (product_id,))
        return cursor.fetchone()


def create_product(form):
    values = _product_values(form)
    try:
        with db_cursor() as (connection, cursor):
            temporary_code = f"TEMP-{uuid4().hex}"
            cursor.execute(
                """INSERT INTO products
                   (product_code, brand, name, category, description, unit_price,
                    quantity_in_stock, reorder_level)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                (temporary_code, *values, LOW_STOCK_THRESHOLD),
            )
            product_id = cursor.lastrowid
            product_code = _generated_product_code(cursor, product_id)
            cursor.execute(
                "UPDATE products SET product_code=%s WHERE product_id=%s",
                (product_code, product_id),
            )
            if values[5]:
                cursor.execute(
                    """INSERT INTO stock_movements
                       (product_id, movement_type, quantity, quantity_after, notes)
                       VALUES (%s, 'initial', %s, %s, %s)""",
                    (product_id, values[5], values[5], "Initial stock"),
                )
            connection.commit()
            return product_id
    except mysql.connector.IntegrityError as error:
        if error.errno == 1062:
            raise ValidationError("A unique product code could not be assigned. Please try again.")
        raise


def update_product(product_id, form):
    values = _product_values(form)
    try:
        with db_cursor() as (connection, cursor):
            cursor.execute(
                "SELECT quantity_in_stock FROM products WHERE product_id=%s AND is_active=1 FOR UPDATE",
                (product_id,),
            )
            previous = cursor.fetchone()
            if previous is None:
                raise ValidationError("Product was not found or has been archived.")
            cursor.execute(
                """UPDATE products
                   SET brand=%s, name=%s, category=%s, description=%s, unit_price=%s, quantity_in_stock=%s,
                       reorder_level=%s
                   WHERE product_id=%s AND is_active=1""",
                (*values, LOW_STOCK_THRESHOLD, product_id),
            )
            stock_change = values[5] - previous["quantity_in_stock"]
            if stock_change:
                cursor.execute(
                    """INSERT INTO stock_movements
                       (product_id, movement_type, quantity, quantity_after, notes)
                       VALUES (%s, 'adjustment', %s, %s, %s)""",
                    (product_id, stock_change, values[5], "Stock adjusted during product edit"),
                )
            connection.commit()
    except mysql.connector.IntegrityError as error:
        if error.errno == 1062:
            raise ValidationError("Product update violated a unique database constraint.")
        raise


def archive_product(product_id):
    with db_cursor() as (connection, cursor):
        cursor.execute(
            "UPDATE products SET is_active=0 WHERE product_id=%s AND is_active=1",
            (product_id,),
        )
        if cursor.rowcount == 0:
            raise ValidationError("Product was not found or has already been archived.")
        connection.commit()


def unarchive_product(product_id):
    with db_cursor() as (connection, cursor):
        cursor.execute(
            "UPDATE products SET is_active=1 WHERE product_id=%s AND is_active=0",
            (product_id,),
        )
        if cursor.rowcount == 0:
            raise ValidationError("Product was not found or is already active.")
        connection.commit()
