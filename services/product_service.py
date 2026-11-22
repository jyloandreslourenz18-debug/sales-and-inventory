from decimal import Decimal, InvalidOperation
from uuid import uuid4

import mysql.connector

from database import db_cursor


class ValidationError(ValueError):
    pass


PRODUCT_BRANDS = ("Black", "Black Elite", "Mamba", "Other")


def _product_values(form):
    brand = form.get("brand", "").strip()
    name = form.get("name", "").strip()
    category = form.get("category", "").strip()
    description = form.get("description", "").strip()
    try:
        price = Decimal(form.get("unit_price", "").strip()).quantize(Decimal("0.01"))
        stock = int(form.get("quantity_in_stock", ""))
        reorder = int(form.get("reorder_level", ""))
    except (InvalidOperation, ValueError):
        raise ValidationError("Enter a valid price and whole-number stock values.")
    if not name or not category:
        raise ValidationError("Product name and category are required.")
    if brand not in PRODUCT_BRANDS:
        raise ValidationError("Choose a valid product brand.")
    if not price.is_finite() or price < 0 or price > Decimal("99999999.99"):
        raise ValidationError("Unit price must be between 0 and 99,999,999.99.")
    if stock < 0 or reorder < 0:
        raise ValidationError("Stock and reorder level cannot be negative.")
    return brand, name, category, description, price, stock, reorder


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


def list_products(search="", include_archived=False, brand="", sellable_only=False):
    query = """
        SELECT product_id, product_code, brand, name, category, description, unit_price,
               quantity_in_stock, reorder_level, is_active, created_at
        FROM products
        WHERE (%s = 1 OR is_active = 1)
          AND (%s = '' OR product_code LIKE %s OR brand LIKE %s OR name LIKE %s OR category LIKE %s)
          AND (%s = '' OR brand = %s)
          AND (%s = 0 OR (unit_price > 0 AND quantity_in_stock > 0))
        ORDER BY brand, name
    """
    term = f"%{search.strip()}%"
    with db_cursor() as (_, cursor):
        cursor.execute(
            query,
            (
                int(include_archived),
                search.strip(),
                term,
                term,
                term,
                term,
                brand,
                brand,
                int(sellable_only),
            ),
        )
        return cursor.fetchall()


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
                (temporary_code, *values),
            )
            product_id = cursor.lastrowid
            product_code = _generated_product_code(cursor, product_id)
            cursor.execute(
                "UPDATE products SET product_code=%s WHERE product_id=%s",
                (product_code, product_id),
            )
            if values[6]:
                cursor.execute(
                    """INSERT INTO stock_movements
                       (product_id, movement_type, quantity, quantity_after, notes)
                       VALUES (%s, 'initial', %s, %s, %s)""",
                    (product_id, values[6], values[6], "Initial stock"),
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
                (*values, product_id),
            )
            stock_change = values[6] - previous["quantity_in_stock"]
            if stock_change:
                cursor.execute(
                    """INSERT INTO stock_movements
                       (product_id, movement_type, quantity, quantity_after, notes)
                       VALUES (%s, 'adjustment', %s, %s, %s)""",
                    (product_id, stock_change, values[6], "Stock adjusted during product edit"),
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
