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

    @patch("routes.sales_routes.list_products", return_value=[])
    def test_new_sale_link_target_renders(self, _list_products):
        response = self.client.get("/sales/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b'href="/sales/"', response.data)


if __name__ == "__main__":
    unittest.main()
