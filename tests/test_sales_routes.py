import unittest
from unittest.mock import patch

from app import create_app


class SalesRouteTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()
        with self.client.session_transaction() as session:
            session["admin_user_id"] = 1
            session["admin_username"] = "test-admin"

    @patch("routes.sales_routes.list_products", return_value=[])
    def test_new_sale_disables_add_item_without_sellable_stock(self, _list_products):
        response = self.client.get("/sales/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b'id="add-sale-item" disabled', response.data)
        self.assertIn(b"No products are ready for sale.", response.data)
        self.assertIn(b'name="csrf_token"', response.data)

    @patch(
        "routes.sales_routes.list_products",
        return_value=[
            {
                "product_id": 7,
                "product_code": "PROD-000007",
                "brand": "Black",
                "name": "Sample",
                "unit_price": 10,
                "quantity_in_stock": 4,
            }
        ],
    )
    def test_new_sale_renders_add_item_template_for_available_products(self, _list_products):
        response = self.client.get("/sales/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b'id="add-sale-item"', response.data)
        self.assertNotIn(b'id="add-sale-item" disabled', response.data)
        self.assertIn(b'id="sale-line-template"', response.data)
        self.assertIn(b'name="product_id"', response.data)
        self.assertEqual(response.data.count(b'class="form-select sale-product-search"'), 2)
        self.assertEqual(response.data.count(b'class="sale-product-options"'), 2)
        self.assertEqual(response.data.count(b'class="sale-stock">'), 2)
        self.assertIn(b'data-stock="4"', response.data)
        self.assertIn(b'name="amount_received"', response.data)
        self.assertIn(b'id="sale-change"', response.data)
        self.assertIn(b'id="complete-sale" type="submit" disabled', response.data)

    @patch("routes.sales_routes.list_products", return_value=[])
    def test_new_sale_link_target_renders(self, _list_products):
        response = self.client.get("/sales/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b'href="/sales/"', response.data)

    @patch("routes.sales_routes.list_products", return_value=[])
    @patch("routes.sales_routes.create_sale", return_value=7)
    def test_new_sale_passes_received_payment_to_sale_service(self, create_sale, _list_products):
        self.client.get("/sales/")
        with self.client.session_transaction() as session:
            csrf_token = session["csrf_token"]

        response = self.client.post(
            "/sales/",
            data={
                "csrf_token": csrf_token,
                "product_id": ["1"],
                "quantity": ["2"],
                "amount_received": "20.00",
            },
        )

        self.assertEqual(response.status_code, 302)
        create_sale.assert_called_once_with(
            [{"product_id": "1", "quantity": "2"}],
            "20.00",
        )

    @patch(
        "routes.sales_routes.list_sales",
        return_value=[
            {
                "sale_id": 7,
                "sale_datetime": "2026-11-26 10:00",
                "item_count": 1,
                "total_amount": 20,
                "status": "completed",
                "products_sold": "PROD-000007 - Sample",
            }
        ],
    )
    def test_sales_history_shows_product_codes_and_searches_by_product(self, list_sales):
        response = self.client.get("/sales/history?q=PROD-000007")
        html = response.get_data(as_text=True)

        self.assertEqual(response.status_code, 200)
        self.assertIn("Products sold", html)
        self.assertIn("PROD-000007 - Sample", html)
        self.assertIn("Transaction ID, product code, or name", html)
        list_sales.assert_called_once_with(
            search="PROD-000007",
            start_date="",
            end_date="",
        )

    @patch(
        "routes.sales_routes.get_sale",
        return_value={
            "sale_id": 7,
            "sale_datetime": "2026-11-26 10:00",
            "total_amount": 14,
            "amount_received": 20,
            "change_amount": 6,
            "status": "completed",
            "items": [],
        },
    )
    def test_receipt_displays_received_payment_and_change(self, _get_sale):
        response = self.client.get("/sales/7")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Amount received", response.data)
        self.assertIn(b"Change", response.data)
        self.assertIn(b"20.00", response.data)
        self.assertIn(b"6.00", response.data)


if __name__ == "__main__":
    unittest.main()
