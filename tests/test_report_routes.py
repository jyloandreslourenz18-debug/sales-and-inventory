import unittest
from unittest.mock import patch

from app import create_app


class ReportPrintTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()
        with self.client.session_transaction() as session:
            session["admin_user_id"] = 1
            session["admin_username"] = "test-admin"

    @patch(
        "routes.report_routes.best_sellers",
        return_value=[
            {
                "name": "Sample product",
                "product_code": "PROD-000001",
                "brand": "Black",
                "quantity_sold": 2,
                "sales_amount": 20,
            }
        ],
    )
    @patch(
        "routes.report_routes.sales_report",
        return_value=(
            {"total_sales": 20, "transaction_count": 1},
            [
                {
                    "sale_id": 7,
                    "sale_datetime": "2026-11-26 10:00",
                    "item_count": 2,
                    "total_amount": 20,
                    "products_sold": "PROD-000001 - Sample product",
                }
            ],
        ),
    )
    def test_sales_report_print_hides_summary_and_best_sellers(self, _sales_report, _best_sellers):
        response = self.client.get("/reports/?type=daily")
        html = response.get_data(as_text=True)

        self.assertEqual(response.status_code, 200)
        self.assertIn('class="panel sales-report-results"', html)
        self.assertIn('class="stat-grid report-stats no-print"', html)
        self.assertIn('class="panel mt-4 no-print"', html)
        self.assertIn("Transaction ID", html)
        self.assertIn("#7", html)
        self.assertIn("PROD-000001 - Sample product", html)
        self.assertIn("<th>Product code</th>", html)


if __name__ == "__main__":
    unittest.main()
