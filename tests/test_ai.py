import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import os
import unittest
from unittest.mock import Mock, patch

from utils.ai import ask_ai, parse_response, DEFAULT_REPLY


class AskAITests(unittest.TestCase):
    def test_parse_response_normalizes_invalid_payload(self):
        parsed = parse_response({"intent": "unknown", "reply": "", "product": 3, "quantity": "two"})
        self.assertEqual(parsed["intent"], "unknown")
        self.assertEqual(parsed["reply"], DEFAULT_REPLY)
        self.assertEqual(parsed["product"], "3")
        self.assertEqual(parsed["quantity"], 0)

    @patch("utils.ai.requests.post")
    def test_ask_ai_uses_remote_api_when_key_is_available(self, mock_post):
        mock_response = Mock()
        mock_response.raise_for_status.return_value = None
        mock_response.json.return_value = {
            "choices": [{"message": {"content": '{"intent":"question","reply":"Hello there","product":"","quantity":0}'}}]
        }
        mock_post.return_value = mock_response

        with patch.dict(os.environ, {"GEMMA_API_KEY": "test-key", "GEMMA_API_BASE_URL": "https://example.test/v1"}, clear=False):
            result = ask_ai("test-model", [{"role": "system", "content": "hi"}])

        self.assertEqual(result["reply"], "Hello there")
        self.assertEqual(result["intent"], "question")
        mock_post.assert_called_once()

    @patch("utils.ai.requests.post")
    def test_ask_ai_uses_gemini_generate_content_when_google_base_url_is_configured(self, mock_post):
        mock_response = Mock()
        mock_response.raise_for_status.return_value = None
        mock_response.json.return_value = {
            "candidates": [{
                "content": {
                    "parts": [
                        {"text": "ignored thought", "thought": True},
                        {"text": '{"intent":"question","reply":"Gemini worked","product":"","quantity":0}'}
                    ]
                }
            }]
        }
        mock_post.return_value = mock_response

        with patch.dict(os.environ, {"GEMMA_API_KEY": "test-key", "GEMMA_API_BASE_URL": "https://generativelanguage.googleapis.com/v1beta"}, clear=False):
            result = ask_ai("test-model", [{"role": "system", "content": "hi"}])

        self.assertEqual(result["reply"], "Gemini worked")
        self.assertEqual(result["intent"], "question")
        self.assertTrue(mock_post.called)
        self.assertIn("/models/test-model:generateContent", mock_post.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
