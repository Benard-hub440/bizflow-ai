import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from werkzeug.security import generate_password_hash
import app as app_module
from utils.rag import extract_text, split_text, search_knowledge, generate_embedding
from utils.prompts import build_system_prompt, build_messages


class RAGPipelineTests(unittest.TestCase):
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
                "GEMINI_API_KEY": "test-gemini-key",
            },
        )
        self.environment.start()
        self.addCleanup(self.environment.stop)

    def test_extract_text_txt(self):
        file_bytes = "Hello World Policy".encode("utf-8")
        text = extract_text("policy.txt", file_bytes)
        self.assertEqual(text, "Hello World Policy")

    def test_extract_text_csv(self):
        file_bytes = "Item,Price\nHammer,250\n".encode("utf-8")
        text = extract_text("catalog.csv", file_bytes)
        self.assertIn("Item | Price", text)
        self.assertIn("Hammer | 250", text)

    def test_split_text(self):
        text = "A" * 1000
        chunks = split_text(text)
        self.assertTrue(len(chunks) > 1)
        # Check size and overlap bounds
        self.assertTrue(all(len(c) <= 800 for c in chunks))

    @patch("utils.rag.requests.post")
    def test_generate_embedding_mocked(self, mock_post):
        mock_response = Mock()
        mock_response.raise_for_status.return_value = None
        mock_response.json.return_value = {"embedding": {"values": [0.1, 0.2, 0.3]}}
        mock_post.return_value = mock_response

        embedding = generate_embedding("test query", "RETRIEVAL_QUERY")
        self.assertEqual(embedding, [0.1, 0.2, 0.3])
        mock_post.assert_called_once()

    def test_build_system_prompt_with_retrieved_knowledge(self):
        business = {"business_name": "Test Hardware", "phone": "+12345", "email": "test@hardware.com", "address": "123 Main"}
        catalog = "ID=1 | NAME=Hammer | PRICE=KES 250"
        retrieved_knowledge = [{"text": "Store returns are accepted within 30 days.", "metadata": {"filename": "policy.txt"}, "distance": 0.1}]
        
        prompt = build_system_prompt(business, catalog, retrieved_knowledge)
        self.assertIn("Test Hardware", prompt)
        self.assertIn("Store returns are accepted within 30 days.", prompt)
        self.assertIn("Source: policy.txt", prompt)

    def test_build_messages_includes_knowledge(self):
        business = {"business_name": "Test Hardware"}
        products = [{"id": 1, "name": "Hammer", "price": 250, "currency": "KES", "stock": 10, "unit": "piece", "available": True, "description": "Good hammer"}]
        history = [{"role": "user", "content": "What is your return policy?"}]
        retrieved_knowledge = [{"text": "30 days return policy.", "metadata": {"filename": "faq.txt"}, "distance": 0.05}]

        messages = build_messages(business, products, history, retrieved_knowledge)
        self.assertEqual(len(messages), 2)
        self.assertIn("30 days return policy.", messages[0]["content"])
        self.assertEqual(messages[1]["content"], "What is your return policy?")

    @patch("app.search_knowledge")
    @patch("app.ask_ai")
    @patch("app.find_business")
    @patch("app.get_or_create_customer")
    @patch("app.store_message")
    @patch("app.claim_message", return_value=True)
    def test_whatsapp_webhook_with_rag_context(
        self, mock_claim, mock_store, mock_customer, mock_find_bus, mock_ask_ai, mock_search_knowledge
    ):
        mock_find_bus.return_value = {"id": 1, "business_name": "Test Hardware", "whatsapp_number": "whatsapp:+20000000000"}
        mock_customer.return_value = {"id": 1, "phone": "whatsapp:+10000000000"}
        mock_search_knowledge.return_value = [{"text": "Returns allowed in 30 days.", "metadata": {"filename": "policy.txt"}, "distance": 0.1}]
        mock_ask_ai.return_value = {"intent": "question", "reply": "We allow returns within 30 days.", "product": "", "quantity": 0}

        params = {"From": "whatsapp:+10000000000", "To": "whatsapp:+20000000000", "Body": "What is your return policy?", "MessageSid": "SM123"}
        signature = app_module.RequestValidator("test-twilio-token").compute_signature(
            "https://example.test/whatsapp", params
        )

        response = self.client.post(
            "/whatsapp",
            data=params,
            headers={"X-Twilio-Signature": signature},
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"We allow returns within 30 days.", response.data)
        mock_search_knowledge.assert_called_once_with(1, "What is your return policy?", top_k=4)
        mock_ask_ai.assert_called_once()


if __name__ == "__main__":
    unittest.main()
