import unittest
from contextlib import contextmanager
from decimal import Decimal
from unittest.mock import patch

from services.product_service import ValidationError, _product_values, create_product
from services.sales_service import create_sale


class FakeConnection:
    def __init__(self):
        self.committed = False
        self.rolled_back = False
        self.started = False

    def start_transaction(self):
        self.started = True

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True


class FakeCursor:
    def __init__(self, products):
        self.products = products
        self.results = []
        self.lastrowid = None
        self.rowcount = 0
        self.executed = []
        self.fail_on = None

    def execute(self, query, params=()):
        if self.fail_on and self.fail_on in query:
            raise RuntimeError("Injected database write failure")
        self.executed.append((query, params))
        if "SELECT product_id, product_code, brand, name, unit_price, quantity_in_stock" in query:
            self.results = [self.products[product_id] for product_id in params if product_id in self.products]
        elif "INSERT INTO sales" in query:
            self.lastrowid = 41
            self.rowcount = 1
        elif "UPDATE products SET quantity_in_stock=quantity_in_stock-" in query:
            self.rowcount = 1

    def fetchall(self):
        return self.results


class FakeProductCursor:
    def __init__(self, existing_codes=()):
        self.existing_codes = set(existing_codes)
        self.lastrowid = 125
        self.result = None
        self.generated_code = None
        self.temporary_code = None

    def execute(self, query, params=()):
        if "INSERT INTO products" in query:
            self.temporary_code = params[0]
        elif "SELECT 1 FROM products WHERE product_code" in query:
            self.result = {"1": 1} if params[0] in self.existing_codes else None
        elif "UPDATE products SET product_code" in query:
            self.generated_code = params[0]

    def fetchone(self):
        return self.result


class ProductValidationTests(unittest.TestCase):
    def setUp(self):
        self.form = {
            "brand": "Black",
            "name": "Sample",
            "category": "General",
            "description": "",
            "unit_price": "10.25",
            "quantity_in_stock": "4",
            "reorder_level": "2",
        }

    def test_accepts_valid_product_values(self):
        values = _product_values(self.form)
        self.assertEqual(values[0], "Black")
        self.assertEqual(values[4], Decimal("10.25"))
        self.assertEqual(values[5:], (4, 2))

    def test_accepts_requested_brands(self):
        for brand in ("Black", "Black Elite", "Mamba"):
            with self.subTest(brand=brand):
                self.form["brand"] = brand
                self.assertEqual(_product_values(self.form)[0], brand)

    def test_rejects_negative_price(self):
        self.form["unit_price"] = "-0.01"
        with self.assertRaises(ValidationError):
            _product_values(self.form)

    def test_rejects_fractional_stock(self):
        self.form["quantity_in_stock"] = "1.5"
        with self.assertRaises(ValidationError):
            _product_values(self.form)

    def test_rejects_unknown_brand(self):
        self.form["brand"] = "Unknown"
        with self.assertRaises(ValidationError):
            _product_values(self.form)


class ProductCodeGenerationTests(unittest.TestCase):
    def test_create_generates_unique_code_from_internal_product_id(self):
        connection = FakeConnection()
        cursor = FakeProductCursor(existing_codes={"PROD-000125"})

        @contextmanager
        def fake_db_cursor():
            yield connection, cursor

        form = {
            "brand": "Black",
            "name": "Sample",
            "category": "General",
            "description": "",
            "unit_price": "10.25",
            "quantity_in_stock": "0",
            "reorder_level": "2",
        }
        with patch("services.product_service.db_cursor", fake_db_cursor):
            product_id = create_product(form)

        self.assertEqual(product_id, 125)
        self.assertTrue(cursor.temporary_code.startswith("TEMP-"))
        self.assertEqual(cursor.generated_code, "PROD-000125-2")
        self.assertTrue(connection.committed)


class SalesTransactionTests(unittest.TestCase):
    def setUp(self):
        self.products = {
            1: {
                "product_id": 1,
                "product_code": "SKU-1",
                "brand": "Black",
                "name": "Notebook",
                "unit_price": Decimal("2.50"),
                "quantity_in_stock": 8,
            },
            2: {
                "product_id": 2,
                "product_code": "SKU-2",
                "brand": "Mamba",
                "name": "Pen",
                "unit_price": Decimal("3.00"),
                "quantity_in_stock": 5,
            },
        }
        self.connection = FakeConnection()
        self.cursor = FakeCursor(self.products)

        @contextmanager
        def fake_db_cursor():
            try:
                yield self.connection, self.cursor
            except Exception:
                self.connection.rollback()
                raise

        self.db_patch = patch("services.sales_service.db_cursor", fake_db_cursor)
        self.db_patch.start()
        self.addCleanup(self.db_patch.stop)

    def test_multiple_lines_calculate_and_commit_once(self):
        sale_id = create_sale(
            [
                {"product_id": "1", "quantity": "2"},
                {"product_id": "2", "quantity": "3"},
            ]
        )
        sale_insert = next(
            params for query, params in self.cursor.executed if "INSERT INTO sales" in query
        )
        self.assertEqual(sale_id, 41)
        self.assertEqual(sale_insert, (Decimal("14.00"),))
        self.assertTrue(self.connection.started)
        self.assertTrue(self.connection.committed)
        self.assertFalse(self.connection.rolled_back)

    def test_insufficient_stock_rolls_back(self):
        with self.assertRaises(ValidationError):
            create_sale([{"product_id": "2", "quantity": "6"}])
        self.assertTrue(self.connection.rolled_back)
        self.assertFalse(self.connection.committed)

    def test_zero_price_product_cannot_be_sold(self):
        self.products[2]["unit_price"] = Decimal("0.00")
        with self.assertRaisesRegex(ValidationError, "Set a selling price"):
            create_sale([{"product_id": "2", "quantity": "1"}])
        self.assertTrue(self.connection.rolled_back)
        self.assertFalse(self.connection.committed)
        self.assertFalse(any("INSERT INTO sales" in query for query, _ in self.cursor.executed))

    def test_repeated_product_lines_are_combined(self):
        create_sale(
            [
                {"product_id": "1", "quantity": "1"},
                {"product_id": "1", "quantity": "2"},
            ]
        )
        item_insert = next(
            params for query, params in self.cursor.executed if "INSERT INTO sale_items" in query
        )
        self.assertEqual(item_insert[2], 3)

    def test_database_write_failure_rolls_back_transaction(self):
        self.cursor.fail_on = "INSERT INTO sale_items"
        with self.assertRaisesRegex(RuntimeError, "Injected database write failure"):
            create_sale([{"product_id": "1", "quantity": "1"}])
        self.assertTrue(self.connection.rolled_back)
        self.assertFalse(self.connection.committed)


if __name__ == "__main__":
    unittest.main()
