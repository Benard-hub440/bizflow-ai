"""Check that the configured AI provider can return a usable response.

Run from the project directory with ``python check_ai.py`` (or use the
project virtual environment: ``venv/bin/python check_ai.py``).
"""

import os
import sys

from utils.ai import ask_ai, fallback_response


def main():
    model = (
        os.getenv("GEMMA_MODEL")
        or os.getenv("OLLAMA_MODEL")
        or "gemma-4-26b-a4b-it"
    ).strip().strip("\"'")

    messages = [
        {
            "role": "system",
            "content": (
                "You are checking an AI service. Return exactly one JSON object "
                "with these four fields: intent, reply, product, and quantity. "
                "Use intent='question', a short greeting in reply, an empty "
                "string for product, and 0 for quantity. Do not add other text."
            ),
        },
        {"role": "user", "content": "Say hello."},
    ]

    print(f"Checking AI provider with model: {model}")
    result = ask_ai(model, messages)

    if result == fallback_response():
        print("AI check failed: the provider returned the safe fallback response.")
        return 1

    print("AI check passed.")
    print(f"Intent: {result['intent']}")
    print(f"Reply: {result['reply']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
