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

    @patch(
        "routes.product_routes.list_products",
        return_value=[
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
        ],
    )
    def test_product_status_uses_fixed_threshold_not_saved_reorder_level(self, _list_products):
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

    def test_product_form_explains_fixed_threshold(self):
        response = self.client.get("/products/new")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Low-stock alert at 10 units or fewer.", response.data)
        self.assertNotIn(b'name="reorder_level"', response.data)


if __name__ == "__main__":
    unittest.main()
