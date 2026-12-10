import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import os
import unittest
from unittest.mock import patch

from werkzeug.security import generate_password_hash


os.environ.setdefault("FLASK_SECRET_KEY", "test-session-secret")
os.environ.setdefault("SHOPKEEPER_PASSWORD_HASH", generate_password_hash("correct-password"))
os.environ.setdefault("TWILIO_AUTH_TOKEN", "test-twilio-token")
os.environ.setdefault("TWILIO_WEBHOOK_URL", "https://example.test/whatsapp")

import app as app_module


class AppSecurityTests(unittest.TestCase):
    def setUp(self):
        self.client = app_module.app.test_client()
        app_module.app.config.update(
            SECRET_KEY="test-session-secret",
            SESSION_COOKIE_SECURE=False,
            TESTING=True,
        )
        self.password_hash = generate_password_hash("correct-password")
        self.environment = patch.dict(
            os.environ,
            {
                "SHOPKEEPER_PASSWORD_HASH": self.password_hash,
                "TWILIO_AUTH_TOKEN": "test-twilio-token",
                "TWILIO_WEBHOOK_URL": "https://example.test/whatsapp",
            },
        )
        self.environment.start()
        self.addCleanup(self.environment.stop)

    def _authenticate(self, csrf_token="valid-csrf-token"):
        with self.client.session_transaction() as session:
            session["shopkeeper_authenticated"] = True
            session["csrf_token"] = csrf_token

    def test_index_redirects_to_shopkeeper(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/shopkeeper")

    def test_dashboard_requires_login(self):
        response = self.client.get("/shopkeeper")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/login")

    def test_login_accepts_configured_password(self):
        response = self.client.post("/login", data={"password": "correct-password"})

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/shopkeeper")

    def test_shopkeeper_template_renders_with_pending_order(self):
        template = app_module.app.jinja_env.get_template("shopkeeper.html")
        with app_module.app.test_request_context("/shopkeeper/1"):
            html = template.render(
                businesses=None,
                business={"id": 1, "business_name": "Test Business", "whatsapp_number": "whatsapp:+20000000000"},
                products=[],
                orders=[{
                    "id": 7,
                    "customer_phone": "whatsapp:+10000000000",
                    "product": "Hammer",
                    "quantity": 2,
                    "unit": "piece",
                    "currency": "KES",
                    "total_price": 500,
                    "ordered_at": None,
                    "status": "pending",
                }],
                messages=[],
            )

        self.assertIn('value="pending"', html)
        self.assertRegex(html, r'value="pending"\s+selected')

    def test_dashboard_write_rejects_invalid_csrf_token(self):
        self._authenticate()
        response = self.client.post(
            "/shopkeeper/1/product/1/restock",
            data={"quantity": "1", "csrf_token": "wrong-token"},
        )

        self.assertEqual(response.status_code, 400)

    @patch("app.get_business", return_value=None)
    def test_dashboard_write_accepts_valid_csrf_token(self, mock_get_business):
        self._authenticate()
        response = self.client.post(
            "/shopkeeper/1/product/1/restock",
            data={"quantity": "1", "csrf_token": "valid-csrf-token"},
        )

        self.assertEqual(response.status_code, 404)
        mock_get_business.assert_called_once_with(1)

    def test_invalid_order_status_is_rejected(self):
        self._authenticate()
        business = {"id": 1, "business_name": "Test Business"}
        with patch("app.get_business", return_value=business):
            response = self.client.post(
                "/shopkeeper/1/order/1",
                data={"status": "arbitrary-status", "csrf_token": "valid-csrf-token"},
            )

        self.assertEqual(response.status_code, 400)
        self.assertIn(b"Invalid order status.", response.data)

    @patch("app.find_business")
    def test_valid_twilio_signature_is_accepted(self, mock_find_business):
        params = {"From": "whatsapp:+10000000000", "To": "whatsapp:+20000000000", "Body": "Hello"}
        signature = app_module.RequestValidator("test-twilio-token").compute_signature(
            "https://example.test/whatsapp", params
        )
        mock_find_business.return_value = None

        response = self.client.post(
            "/whatsapp",
            data=params,
            headers={"X-Twilio-Signature": signature},
        )

        self.assertEqual(response.status_code, 200)
        mock_find_business.assert_called_once_with(params["To"])

    @patch("app.find_business")
    def test_invalid_twilio_signature_is_rejected_before_database_work(self, mock_find_business):
        response = self.client.post(
            "/whatsapp",
            data={"From": "whatsapp:+10000000000", "To": "whatsapp:+20000000000", "Body": "Hello"},
            headers={"X-Twilio-Signature": "invalid"},
        )

        self.assertEqual(response.status_code, 403)
        mock_find_business.assert_not_called()


if __name__ == "__main__":
    unittest.main()
