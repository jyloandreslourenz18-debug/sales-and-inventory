import unittest
from contextlib import contextmanager
from decimal import Decimal
from unittest.mock import patch

from services.inventory_service import get_inventory, get_inventory_summary
from services.product_service import (
    ValidationError,
    _product_values,
    create_product,
    list_products,
    unarchive_product,
    update_product,
)
from services.report_service import current_inventory, sales_report
from services.sales_service import create_sale, list_sales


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
        self.insert_params = None
        self.update_params = None

    def execute(self, query, params=()):
        if "INSERT INTO products" in query:
            self.temporary_code = params[0]
            self.insert_params = params
        elif "SELECT quantity_in_stock FROM products" in query:
            self.result = {"quantity_in_stock": 4}
        elif "SELECT 1 FROM products WHERE product_code" in query:
            self.result = {"1": 1} if params[0] in self.existing_codes else None
        elif "UPDATE products SET product_code" in query:
            self.generated_code = params[0]
        elif "SET brand=" in query:
            self.update_params = params

    def fetchone(self):
        return self.result


class FakeArchiveCursor:
    def __init__(self, rowcount):
        self.rowcount = rowcount
        self.executed = []

    def execute(self, query, params=()):
        self.executed.append((query, params))


class ProductValidationTests(unittest.TestCase):
    def setUp(self):
        self.form = {
            "brand": "Black",
            "name": "Sample",
            "category": "General",
            "description": "",
            "unit_price": "10.25",
            "quantity_in_stock": "4",
        }

    def test_accepts_valid_product_values(self):
        values = _product_values(self.form)
        self.assertEqual(values[0], "Black")
        self.assertEqual(values[4], Decimal("10.25"))
        self.assertEqual(values[5:], (4,))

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
        }
        with patch("services.product_service.db_cursor", fake_db_cursor):
            product_id = create_product(form)

        self.assertEqual(product_id, 125)
        self.assertTrue(cursor.temporary_code.startswith("TEMP-"))
        self.assertEqual(cursor.insert_params[-1], 10)
        self.assertEqual(cursor.generated_code, "PROD-000125-2")
        self.assertTrue(connection.committed)

    def test_update_persists_the_fixed_low_stock_threshold(self):
        connection = FakeConnection()
        cursor = FakeProductCursor()

        @contextmanager
        def fake_db_cursor():
            yield connection, cursor

        form = {
            "brand": "Black",
            "name": "Sample",
            "category": "General",
            "description": "",
            "unit_price": "10.25",
            "quantity_in_stock": "4",
        }
        with patch("services.product_service.db_cursor", fake_db_cursor):
            update_product(125, form)

        self.assertEqual(cursor.update_params[-2], 10)
        self.assertTrue(connection.committed)


class ProductUnarchiveTests(unittest.TestCase):
    def test_unarchive_activates_product_and_commits(self):
        connection = FakeConnection()
        cursor = FakeArchiveCursor(rowcount=1)

        @contextmanager
        def fake_db_cursor():
            yield connection, cursor

        with patch("services.product_service.db_cursor", fake_db_cursor):
            unarchive_product(125)

        self.assertEqual(
            cursor.executed,
            [("UPDATE products SET is_active=1 WHERE product_id=%s AND is_active=0", (125,))],
        )
        self.assertTrue(connection.committed)

    def test_unarchive_rejects_missing_or_active_product(self):
        connection = FakeConnection()
        cursor = FakeArchiveCursor(rowcount=0)

        @contextmanager
        def fake_db_cursor():
            yield connection, cursor

        with patch("services.product_service.db_cursor", fake_db_cursor):
            with self.assertRaisesRegex(ValidationError, "already active"):
                unarchive_product(125)

        self.assertFalse(connection.committed)


class QueryRecordingCursor:
    def __init__(self):
        self.query = ""
        self.params = ()

    def execute(self, query, params=()):
        self.query = " ".join(query.split())
        self.params = params

    def fetchall(self):
        return []

    def fetchone(self):
        return {}


class PaginationCursor:
    def __init__(self):
        self.executed = []

    def execute(self, query, params=()):
        self.executed.append((" ".join(query.split()), params))

    def fetchone(self):
        return {"total": 25}

    def fetchall(self):
        return []


class PaginationTests(unittest.TestCase):
    def test_all_brands_does_not_restrict_the_product_query(self):
        cursor = PaginationCursor()

        @contextmanager
        def fake_db_cursor():
            yield None, cursor

        with patch("services.product_service.db_cursor", fake_db_cursor):
            list_products(
                brand="",
                page=1,
            )

        query, params = cursor.executed[1]
        self.assertIn("AND (%s = '' OR brand = %s)", query)
        self.assertEqual(params[6:10], ("", "", 0, 0))

    def test_archived_only_filter_is_applied(self):
        cursor = PaginationCursor()

        @contextmanager
        def fake_db_cursor():
            yield None, cursor

        with patch("services.product_service.db_cursor", fake_db_cursor):
            list_products(
                include_archived=True,
                brand="Mamba",
                page=2,
                per_page=10,
                archived_only=True,
            )

        count_query, count_params = cursor.executed[0]
        query, params = cursor.executed[1]
        self.assertIn("AND (%s = 0 OR is_active = 0)", count_query)
        self.assertIn("AND (%s = 0 OR is_active = 0)", query)
        self.assertEqual(params[6:10], ("Mamba", "Mamba", 1, 0))
        self.assertEqual(count_params[6:10], params[6:10])
        self.assertEqual(params[-2:], (10, 10))

    def test_products_are_sorted_by_name_before_database_pagination(self):
        cursor = PaginationCursor()

        @contextmanager
        def fake_db_cursor():
            yield None, cursor

        with patch("services.product_service.db_cursor", fake_db_cursor):
            products = list_products(page=2, per_page=10)

        query, params = cursor.executed[-1]
        self.assertIn("ORDER BY name, brand, product_id LIMIT %s OFFSET %s", query)
        self.assertEqual(params[-2:], (10, 10))
        self.assertEqual(products.total, 25)

    def test_inventory_is_sorted_by_name_before_database_pagination(self):
        cursor = PaginationCursor()

        @contextmanager
        def fake_db_cursor():
            yield None, cursor

        with patch("services.inventory_service.db_cursor", fake_db_cursor):
            products = get_inventory(page=2, per_page=10)

        query, params = cursor.executed[-1]
        self.assertIn("ORDER BY p.name, p.brand, p.product_id LIMIT %s OFFSET %s", query)
        self.assertEqual(params[-2:], (10, 10))
        self.assertEqual(products.total, 25)


class LowStockThresholdTests(unittest.TestCase):
    def test_inventory_filters_use_ten_as_the_low_stock_boundary(self):
        for status, operator in (("low", "<="), ("available", ">")):
            with self.subTest(status=status):
                cursor = QueryRecordingCursor()

                @contextmanager
                def fake_db_cursor():
                    yield None, cursor

                with patch("services.inventory_service.db_cursor", fake_db_cursor):
                    get_inventory(status=status)

                self.assertIn(f"p.quantity_in_stock {operator} %s", cursor.query)
                self.assertIn(
                    "p.quantity_in_stock<=%s THEN 'Low stock'",
                    cursor.query,
                )
                self.assertEqual(cursor.params, (10, 10))

    def test_inventory_summary_uses_ten_for_its_low_stock_count(self):
        cursor = QueryRecordingCursor()

        @contextmanager
        def fake_db_cursor():
            yield None, cursor

        with patch("services.inventory_service.db_cursor", fake_db_cursor):
            get_inventory_summary()

        self.assertIn("quantity_in_stock <= %s", cursor.query)
        self.assertEqual(cursor.params, (10,))

    def test_low_stock_report_uses_ten_for_filter_and_status(self):
        cursor = QueryRecordingCursor()

        @contextmanager
        def fake_db_cursor():
            yield None, cursor

        with patch("services.report_service.db_cursor", fake_db_cursor):
            current_inventory(low_stock=True)

        self.assertIn("quantity_in_stock <= %s", cursor.query)
        self.assertIn("quantity_in_stock<=%s THEN 'Low stock'", cursor.query)
        self.assertEqual(cursor.params, (10, 10))


class SalesProductCodeQueryTests(unittest.TestCase):
    def test_sales_history_includes_product_codes_and_searches_by_product(self):
        cursor = QueryRecordingCursor()

        @contextmanager
        def fake_db_cursor():
            yield None, cursor

        with patch("services.sales_service.db_cursor", fake_db_cursor):
            list_sales(search="SKU-1")

        self.assertIn("GROUP_CONCAT", cursor.query)
        self.assertIn("p.product_code", cursor.query)
        self.assertIn("EXISTS", cursor.query)
        self.assertEqual(cursor.params[:3], ("%SKU-1%", "%SKU-1%", "%SKU-1%"))

    def test_sales_report_includes_product_codes_per_transaction(self):
        cursor = QueryRecordingCursor()

        @contextmanager
        def fake_db_cursor():
            yield None, cursor

        with patch("services.report_service.db_cursor", fake_db_cursor):
            sales_report("2026-11-01", "2026-11-30")

        self.assertIn("GROUP_CONCAT", cursor.query)
        self.assertIn("p.product_code", cursor.query)
        self.assertIn("AS products_sold", cursor.query)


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
            ],
            "20.00",
        )
        sale_insert = next(
            params for query, params in self.cursor.executed if "INSERT INTO sales" in query
        )
        self.assertEqual(sale_id, 41)
        self.assertEqual(
            sale_insert,
            (Decimal("14.00"), Decimal("20.00"), Decimal("6.00")),
        )
        self.assertTrue(self.connection.started)
        self.assertTrue(self.connection.committed)
        self.assertFalse(self.connection.rolled_back)

    def test_insufficient_stock_rolls_back(self):
        with self.assertRaises(ValidationError):
            create_sale([{"product_id": "2", "quantity": "6"}], "20.00")
        self.assertTrue(self.connection.rolled_back)
        self.assertFalse(self.connection.committed)
        self.assertFalse(any("INSERT INTO sales" in query for query, _ in self.cursor.executed))

    def test_zero_price_product_cannot_be_sold(self):
        self.products[2]["unit_price"] = Decimal("0.00")
        with self.assertRaisesRegex(ValidationError, "Set a selling price"):
            create_sale([{"product_id": "2", "quantity": "1"}], "20.00")
        self.assertTrue(self.connection.rolled_back)
        self.assertFalse(self.connection.committed)
        self.assertFalse(any("INSERT INTO sales" in query for query, _ in self.cursor.executed))

    def test_repeated_product_lines_are_combined(self):
        create_sale(
            [
                {"product_id": "1", "quantity": "1"},
                {"product_id": "1", "quantity": "2"},
            ],
            "10.00",
        )
        item_insert = next(
            params for query, params in self.cursor.executed if "INSERT INTO sale_items" in query
        )
        self.assertEqual(item_insert[2], 3)

    def test_insufficient_payment_rejects_sale_before_insert(self):
        with self.assertRaisesRegex(ValidationError, "Payment is insufficient"):
            create_sale([{"product_id": "1", "quantity": "1"}], "2.49")

        self.assertTrue(self.connection.rolled_back)
        self.assertFalse(any("INSERT INTO sales" in query for query, _ in self.cursor.executed))

    def test_payment_rejects_more_than_two_decimal_places(self):
        with self.assertRaisesRegex(ValidationError, "at most two decimal places"):
            create_sale([{"product_id": "1", "quantity": "1"}], "3.001")

    def test_database_write_failure_rolls_back_transaction(self):
        self.cursor.fail_on = "INSERT INTO sale_items"
        with self.assertRaisesRegex(RuntimeError, "Injected database write failure"):
            create_sale([{"product_id": "1", "quantity": "1"}], "10.00")
        self.assertTrue(self.connection.rolled_back)
        self.assertFalse(self.connection.committed)


if __name__ == "__main__":
    unittest.main()
