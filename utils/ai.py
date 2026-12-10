
import json
import os
import time

import requests
from dotenv import load_dotenv


# --------------------------------------------------
# ENVIRONMENT CONFIGURATION
# --------------------------------------------------

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(PROJECT_ROOT, ".env"), override=False)

VALID_INTENTS = {"order", "question", "unknown"}

DEFAULT_REPLY = (
    "Thanks for your message! Our system is currently experiencing high volume. Please try your request again in a moment."
)

REQUEST_TIMEOUT = 60
FALLBACK_MODELS = ["gemini-3.5-flash-lite", "gemini-1.5-flash", "gemini-1.5-flash-8b"]



# --------------------------------------------------
# RESPONSE HANDLING
# --------------------------------------------------

def fallback_response():
    """Return a safe response when AI processing fails."""
    return {
        "intent": "unknown",
        "reply": DEFAULT_REPLY,
        "product": "",
        "quantity": 0,
    }


def parse_response(value):
    """Validate and normalize the AI response."""

    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            return {
                "intent": "unknown",
                "reply": value.strip() or DEFAULT_REPLY,
                "product": "",
                "quantity": 0,
            }

    if not isinstance(value, dict):
        raise ValueError("AI response must be a JSON object.")

    intent = str(value.get("intent", "unknown")).casefold().strip()

    if intent not in VALID_INTENTS:
        intent = "unknown"

    reply = str(value.get("reply", "")).strip()
    product = str(value.get("product", "")).strip()

    try:
        quantity = int(value.get("quantity", 0))
    except (TypeError, ValueError):
        quantity = 0

    return {
        "intent": intent,
        "reply": reply or DEFAULT_REPLY,
        "product": product,
        "quantity": max(0, quantity),
    }


# --------------------------------------------------
# API CONFIGURATION
# --------------------------------------------------

def get_api_credentials():
    """Read remote AI credentials from environment variables."""

    api_key = (
        os.getenv("GEMINI_API_KEY")
        or os.getenv("GEMMA_API_KEY")
        or os.getenv("OPENAI_API_KEY")
        or ""
    ).strip().strip("\"'")

    base_url = (
        os.getenv("GEMMA_API_BASE_URL")
        or os.getenv("OPENAI_BASE_URL")
        or ""
    ).strip().strip("\"'")

    return api_key, base_url.rstrip("/")


def build_provider_endpoints(base_url):
    """Build the configured remote provider endpoint."""

    if not base_url:
        return [
            "https://api.openai.com/v1/chat/completions",
            "https://openrouter.ai/api/v1/chat/completions",
            "https://api.groq.com/openai/v1/chat/completions",
        ]

    if not base_url.startswith(("http://", "https://")):
        raise ValueError("Invalid AI API base URL.")

    if "generativelanguage.googleapis.com" in base_url:
        return [base_url]

    if base_url.endswith("/chat/completions"):
        return [base_url]

    return [f"{base_url}/chat/completions"]


# --------------------------------------------------
# GOOGLE GEMINI REQUEST HELPERS
# --------------------------------------------------

def build_google_contents(messages):
    """Convert chat messages into Gemini conversation format."""

    contents = []

    for message in messages:
        role = message.get("role", "user")

        if role == "system":
            continue

        if role == "assistant":
            role = "model"
        else:
            role = "user"

        contents.append({
            "role": role,
            "parts": [
                {"text": str(message.get("content", ""))}
            ],
        })

    return contents


def build_google_system_instruction(messages):
    """Extract system instructions for Gemini."""

    for message in messages:
        if message.get("role") == "system" and message.get("content"):
            return {
                "parts": [
                    {"text": str(message["content"])}
                ]
            }

    return None


# --------------------------------------------------
# AI RESPONSE EXTRACTION
# --------------------------------------------------

def extract_remote_content(payload):
    """Extract generated text from supported provider responses."""

    if not isinstance(payload, dict):
        return None

    # OpenAI-compatible responses
    choices = payload.get("choices") or []

    if choices:
        message = choices[0].get("message", {})
        content = message.get("content")

        if content is not None:
            return content

    # Gemini responses
    candidates = payload.get("candidates") or []

    for candidate in candidates:
        content = candidate.get("content", {})
        parts = content.get("parts", [])

        texts = [
            part["text"]
            for part in parts
            if isinstance(part, dict)
            and part.get("text") is not None
            and not part.get("thought")
        ]

        if texts:
            return "".join(texts)

    return payload.get("content")


# --------------------------------------------------
# REMOTE AI REQUEST
# --------------------------------------------------

def request_openai_compatible(endpoint, api_key, model, messages):
    """Send a request to an OpenAI-compatible provider."""

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0,
        "response_format": {"type": "json_object"},
    }

    response = requests.post(
        endpoint,
        headers=headers,
        json=payload,
        timeout=REQUEST_TIMEOUT,
    )

    response.raise_for_status()

    return response.json()


def request_google(endpoint, api_key, model, messages):
    """Send a request to Google's Gemini API with retry and backoff on rate limits."""

    url = f"{endpoint}/models/{model}:generateContent"

    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": api_key,
    }

    payload = {
        "contents": build_google_contents(messages),
        "generationConfig": {
            "temperature": 0,
            "maxOutputTokens": 1024,
            "responseMimeType": "application/json",
        },
    }

    system_instruction = build_google_system_instruction(messages)

    if system_instruction:
        payload["systemInstruction"] = system_instruction

    for attempt in range(3):
        try:
            response = requests.post(
                url,
                headers=headers,
                json=payload,
                timeout=REQUEST_TIMEOUT,
            )
            if response.status_code == 429:
                if attempt < 2:
                    time.sleep((attempt + 1) * 3)
                    continue
            response.raise_for_status()
            return response.json()
        except requests.RequestException:
            if attempt == 2:
                raise
            time.sleep((attempt + 1) * 2)

    raise RuntimeError("Gemini request failed after retries.")


# --------------------------------------------------
# MAIN AI FUNCTION
# --------------------------------------------------

def ask_ai(model, messages):
    """
    Send messages to the configured remote AI provider.

    Returns a normalized response or a safe fallback.
    No local Ollama fallback is used.
    """

    model_name = (model or "").strip().strip("\"'")

    if not model_name:
        return fallback_response()

    api_key, base_url = get_api_credentials()

    if not api_key:
        print("AI configuration error: API key is missing.")
        return fallback_response()

    models_to_try = [model_name]
    for m in FALLBACK_MODELS:
        if m not in models_to_try:
            models_to_try.append(m)

    try:
        endpoints = build_provider_endpoints(base_url)

        for current_model in models_to_try:
            for endpoint in endpoints:
                try:
                    if "generativelanguage.googleapis.com" in endpoint:
                        payload = request_google(
                            endpoint,
                            api_key,
                            current_model,
                            messages,
                        )
                    else:
                        payload = request_openai_compatible(
                            endpoint,
                            api_key,
                            current_model,
                            messages,
                        )

                    content = extract_remote_content(payload)

                    if not content:
                        raise ValueError("AI returned an empty response.")

                    return parse_response(content)

                except Exception as exc:
                    print(
                        f"AI request failed with model {current_model} at ({endpoint}): {exc}"
                    )
                    continue

        print("All configured AI endpoints and models failed.")

    except (ValueError, requests.RequestException) as exc:
        print(f"AI configuration/request error: {type(exc).__name__}")

    return fallback_response()
