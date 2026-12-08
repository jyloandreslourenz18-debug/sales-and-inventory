from collections import defaultdict
from decimal import Decimal, InvalidOperation

from database import db_cursor
from services.product_service import ValidationError


def create_sale(lines, amount_received):
    try:
        amount_received = Decimal(str(amount_received).strip())
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError("Enter a valid payment amount.")
    if not amount_received.is_finite() or amount_received < 0:
        raise ValidationError("Payment amount cannot be negative.")
    try:
        rounded_payment = amount_received.quantize(Decimal("0.01"))
    except InvalidOperation:
        raise ValidationError("Enter a valid payment amount.")
    if amount_received != rounded_payment:
        raise ValidationError("Payment amount can have at most two decimal places.")
    amount_received = rounded_payment
    if amount_received > Decimal("9999999999.99"):
        raise ValidationError("Payment amount is too large.")

    quantities = defaultdict(int)
    for line in lines:
        try:
            product_id = int(line.get("product_id", ""))
            quantity = int(line.get("quantity", ""))
        except (TypeError, ValueError):
            raise ValidationError("Choose products and enter positive whole-number quantities.")
        if product_id <= 0 or quantity <= 0:
            raise ValidationError("Sale quantities must be positive whole numbers.")
        quantities[product_id] += quantity
    if not quantities:
        raise ValidationError("Add at least one product to the sale.")

    product_ids = sorted(quantities)
    placeholders = ", ".join(["%s"] * len(product_ids))
    with db_cursor() as (connection, cursor):
        connection.start_transaction()
        cursor.execute(
            f"""SELECT product_id, product_code, brand, name, unit_price, quantity_in_stock
                FROM products WHERE is_active=1 AND product_id IN ({placeholders})
                ORDER BY product_id FOR UPDATE""",
            tuple(product_ids),
        )
        products = {row["product_id"]: row for row in cursor.fetchall()}
        if len(products) != len(product_ids):
            raise ValidationError("One or more selected products are unavailable.")

        sale_lines = []
        total = Decimal("0.00")
        for product_id in product_ids:
            product = products[product_id]
            quantity = quantities[product_id]
            price = Decimal(product["unit_price"])
            if price <= 0:
                raise ValidationError(
                    f"Set a selling price for {product['brand']} {product['name']} before sale."
                )
            if product["quantity_in_stock"] < quantity:
                raise ValidationError(
                    f"Insufficient stock for {product['brand']} {product['name']}. "
                    f"Available: {product['quantity_in_stock']}."
                )
            subtotal = (price * quantity).quantize(Decimal("0.01"))
            total += subtotal
            sale_lines.append(
                {
                    "product_id": product_id,
                    "product_code": product["product_code"],
                    "brand": product["brand"],
                    "name": product["name"],
                    "quantity": quantity,
                    "unit_price": price,
                    "line_subtotal": subtotal,
                    "quantity_after": product["quantity_in_stock"] - quantity,
                }
            )

        if amount_received < total:
            raise ValidationError(
                f"Payment is insufficient. Sale total is ₱{total:,.2f}."
            )
        change_amount = amount_received - total

        cursor.execute(
            """INSERT INTO sales
               (total_amount, amount_received, change_amount, status)
               VALUES (%s, %s, %s, 'completed')""",
            (total, amount_received, change_amount),
        )
        sale_id = cursor.lastrowid
        for item in sale_lines:
            cursor.execute(
                """INSERT INTO sale_items
                   (sale_id, product_id, quantity, unit_price_at_sale, line_subtotal)
                   VALUES (%s, %s, %s, %s, %s)""",
                (
                    sale_id,
                    item["product_id"],
                    item["quantity"],
                    item["unit_price"],
                    item["line_subtotal"],
                ),
            )
            cursor.execute(
                """UPDATE products SET quantity_in_stock=quantity_in_stock-%s
                   WHERE product_id=%s AND quantity_in_stock >= %s""",
                (item["quantity"], item["product_id"], item["quantity"]),
            )
            if cursor.rowcount != 1:
                raise ValidationError("Stock changed while processing the sale. Please try again.")
            cursor.execute(
                """INSERT INTO stock_movements
                   (product_id, movement_type, quantity, quantity_after, reference_sale_id, notes)
                   VALUES (%s, 'sale', %s, %s, %s, %s)""",
                (
                    item["product_id"],
                    -item["quantity"],
                    item["quantity_after"],
                    sale_id,
                    f"Sale #{sale_id}",
                ),
            )
        connection.commit()
        return sale_id


def list_sales(search="", start_date="", end_date=""):
    conditions = ["s.status='completed'"]
    params = []
    search = search.strip()
    if search:
        search_pattern = f"%{search}%"
        conditions.append(
            """(CAST(s.sale_id AS CHAR) LIKE %s OR EXISTS (
                   SELECT 1 FROM sale_items searched_item
                   JOIN products searched_product
                     ON searched_product.product_id=searched_item.product_id
                   WHERE searched_item.sale_id=s.sale_id
                     AND (searched_product.product_code LIKE %s
                          OR searched_product.name LIKE %s)
               ))"""
        )
        params.extend((search_pattern, search_pattern, search_pattern))
    if start_date:
        conditions.append("s.sale_datetime >= %s")
        params.append(f"{start_date} 00:00:00")
    if end_date:
        conditions.append("s.sale_datetime < DATE_ADD(%s, INTERVAL 1 DAY)")
        params.append(end_date)
    with db_cursor() as (_, cursor):
        cursor.execute(
            f"""SELECT s.sale_id, s.sale_datetime, s.total_amount, s.status,
                       COUNT(si.sale_item_id) AS item_count,
                       GROUP_CONCAT(
                           CONCAT(p.product_code, ' - ', p.name)
                           ORDER BY p.product_code SEPARATOR ' | '
                       ) AS products_sold
                FROM sales s LEFT JOIN sale_items si ON si.sale_id=s.sale_id
                LEFT JOIN products p ON p.product_id=si.product_id
                WHERE {' AND '.join(conditions)}
                GROUP BY s.sale_id, s.sale_datetime, s.total_amount, s.status
                ORDER BY s.sale_datetime DESC""",
            tuple(params),
        )
        return cursor.fetchall()


def get_sale(sale_id):
    with db_cursor() as (_, cursor):
        cursor.execute(
            """SELECT sale_id, sale_datetime, total_amount, amount_received,
                      change_amount, status
               FROM sales WHERE sale_id=%s""",
            (sale_id,),
        )
        sale = cursor.fetchone()
        if sale is None:
            return None
        cursor.execute(
            """SELECT p.product_code, p.brand, p.name, si.quantity,
                      si.unit_price_at_sale AS unit_price, si.line_subtotal
               FROM sale_items si JOIN products p ON p.product_id=si.product_id
               WHERE si.sale_id=%s ORDER BY si.sale_item_id""",
            (sale_id,),
        )
        sale["items"] = cursor.fetchall()
        return sale
