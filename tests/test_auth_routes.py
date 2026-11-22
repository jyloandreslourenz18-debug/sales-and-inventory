import re
import unittest
from unittest.mock import patch

from app import create_app


class AdminLoginTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    def csrf_token(self, response):
        match = re.search(rb'name="csrf_token" value="([^"]+)"', response.data)
        self.assertIsNotNone(match)
        return match.group(1).decode()

    def test_admin_pages_require_login(self):
        response = self.client.get("/products/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login?next=/products/", response.headers["Location"])

    def test_login_renders_password_visibility_toggle(self):
        response = self.client.get("/login")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'id="toggle-password"', response.data)
        self.assertIn(b'aria-label="Show password"', response.data)
        self.assertIn(b"/static/js/app.js", response.data)

    @patch("routes.auth_routes.authenticate_admin")
    def test_login_and_logout_require_valid_csrf(self, authenticate):
        authenticate.return_value = {"user_id": 12, "username": "store-admin"}
        login_page = self.client.get("/login")
        token = self.csrf_token(login_page)

        rejected = self.client.post(
            "/login", data={"username": "store-admin", "password": "pw"}
        )
        self.assertEqual(rejected.status_code, 400)

        response = self.client.post(
            "/login",
            data={
                "username": "store-admin",
                "password": "password",
                "csrf_token": token,
            },
            follow_redirects=False,
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.headers["Location"].endswith("/"))
        self.assertEqual(self.client.get("/login").status_code, 302)

        protected_page = self.client.get("/products/")
        logout_token = self.csrf_token(protected_page)
        logout = self.client.post(
            "/logout", data={"csrf_token": logout_token}, follow_redirects=False
        )
        self.assertEqual(logout.status_code, 302)
        self.assertEqual(self.client.get("/products/").status_code, 302)

    @patch("routes.auth_routes.authenticate_admin")
    def test_login_rejects_external_redirect_target(self, authenticate):
        authenticate.return_value = {"user_id": 12, "username": "store-admin"}
        login_page = self.client.get("/login?next=%2F%2Fevil.example")
        token = self.csrf_token(login_page)
        response = self.client.post(
            "/login?next=%2F%2Fevil.example",
            data={
                "username": "store-admin",
                "password": "password",
                "csrf_token": token,
            },
            follow_redirects=False,
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.headers["Location"].endswith("/"))


if __name__ == "__main__":
    unittest.main()
