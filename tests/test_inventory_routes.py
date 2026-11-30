import re
import unittest
from contextlib import contextmanager
from unittest.mock import patch

from app import create_app


class DashboardCursor:
    def __init__(self):
        self.executed = []

    def execute(self, query, params=()):
        self.executed.append((" ".join(query.split()), params))

    def fetchone(self):
        query = self.executed[-1][0]
        if "COUNT(*) AS total_products" in query:
            return {"total_products": 2, "total_stock": 21, "low_stock": 1}
        return {"total_sales": 0}

    def fetchall(self):
        return []


class LowStockRouteTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()
        with self.client.session_transaction() as session:
            session["admin_user_id"] = 1
            session["admin_username"] = "test-admin"

    def test_dashboard_counts_products_at_ten_or_fewer(self):
        cursor = DashboardCursor()

        @contextmanager
        def fake_db_cursor():
            yield None, cursor

        with patch("routes.dashboard_routes.db_cursor", fake_db_cursor), patch(
            "routes.dashboard_routes.get_inventory", return_value=[]
        ):
            response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        query, params = cursor.executed[0]
        self.assertIn("quantity_in_stock <= %s", query)
        self.assertEqual(params, (10,))
        self.assertIn(b"Low-stock products", response.data)

    def test_product_status_uses_fixed_threshold_not_saved_reorder_level(self):
        products = [
            {
                "product_id": 1,
                "product_code": "PROD-000001",
                "brand": "Black",
                "name": "At threshold",
                "category": "General",
                "unit_price": 10,
                "quantity_in_stock": 10,
                "reorder_level": 2,
                "is_active": 1,
            },
            {
                "product_id": 2,
                "product_code": "PROD-000002",
                "brand": "Black",
                "name": "Above threshold",
                "category": "General",
                "unit_price": 10,
                "quantity_in_stock": 11,
                "reorder_level": 20,
                "is_active": 1,
            },
        ]
        with patch("routes.product_routes.list_products", return_value=products):
            response = self.client.get("/products/")
        html = response.get_data(as_text=True)

        self.assertEqual(response.status_code, 200)
        low_stock_row = re.search(
            r"<tr>\s*<td><strong>At threshold</strong>.*?</tr>", html, re.DOTALL
        )
        available_row = re.search(
            r"<tr>\s*<td><strong>Above threshold</strong>.*?</tr>", html, re.DOTALL
        )
        self.assertIsNotNone(low_stock_row)
        self.assertIsNotNone(available_row)
        self.assertIn('text-bg-warning">Low stock</span>', low_stock_row.group(0))
        self.assertIn('text-bg-success">Active</span>', available_row.group(0))

    def test_brand_filter_is_applied(self):
        with patch("routes.product_routes.list_products", return_value=[]) as list_products:
            response = self.client.get("/products/?brand=Mamba")

        self.assertEqual(response.status_code, 200)
        list_products.assert_called_once()
        self.assertEqual(list_products.call_args.kwargs["brand"], "Mamba")
        self.assertIn(b'Filter by brand', response.data)

    def test_archived_products_button_shows_only_archived_products(self):
        with patch("routes.product_routes.list_products", return_value=[]) as list_products:
            response = self.client.get("/products/?show_archived=1")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(list_products.call_args.kwargs["archived_only"])
        self.assertIn(b"Archived products", response.data)
        self.assertIn(b"Back to products", response.data)
        self.assertNotIn(b"Include archived", response.data)

    def test_products_page_omits_category_and_page_size_controls(self):
        with patch("routes.product_routes.list_products", return_value=[]):
            response = self.client.get("/products/")

        self.assertEqual(response.status_code, 200)
        self.assertNotIn(b"All categories", response.data)
        self.assertNotIn(b"20 per page", response.data)

    def test_product_form_explains_fixed_threshold(self):
        response = self.client.get("/products/new")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Low-stock alert at 10 units or fewer.", response.data)
        self.assertNotIn(b'name="reorder_level"', response.data)


class ProductArchiveRouteTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()
        with self.client.session_transaction() as session:
            session["admin_user_id"] = 1
            session["admin_username"] = "test-admin"
            session["csrf_token"] = "test-csrf-token"

    @patch("routes.product_routes.archive_product")
    def test_successful_archive_redirects_to_archived_products(self, archive_product):
        response = self.client.post(
            "/products/17/archive",
            data={"csrf_token": "test-csrf-token"},
        )

        archive_product.assert_called_once_with(17)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/products/?show_archived=1")

    @patch(
        "routes.product_routes.list_products",
        return_value=[
            {
                "product_id": 17,
                "product_code": "PROD-000017",
                "brand": "Black",
                "name": "Archived sample",
                "category": "General",
                "unit_price": 10,
                "quantity_in_stock": 4,
                "is_active": 0,
            }
        ],
    )
    def test_archived_product_has_an_unarchive_action(self, _list_products):
        response = self.client.get("/products/?show_archived=1")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b'action="/products/17/unarchive"', response.data)
        self.assertIn(b"Unarchive", response.data)

    @patch("routes.product_routes.unarchive_product")
    def test_successful_unarchive_redirects_to_active_products(self, unarchive_product):
        response = self.client.post(
            "/products/17/unarchive",
            data={"csrf_token": "test-csrf-token"},
        )

        unarchive_product.assert_called_once_with(17)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/products/")


if __name__ == "__main__":
    unittest.main()
