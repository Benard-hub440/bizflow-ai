import json
import os

import ollama
import requests
from dotenv import load_dotenv


PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(dotenv_path=os.path.join(PROJECT_ROOT, ".env"), override=False)


VALID_INTENTS = {"order", "question", "unknown"}
RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "intent": {"type": "string", "enum": sorted(VALID_INTENTS)},
        "reply": {"type": "string"},
        "product": {"type": "string"},
        "quantity": {"type": "integer", "minimum": 0},
    },
    "required": ["intent", "reply", "product", "quantity"],
    "additionalProperties": False,
}


def fallback_response():
    return {
        "intent": "unknown",
        "reply": "Sorry, I could not process that message. Please try again.",
        "product": "",
        "quantity": 0,
    }


def parse_response(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            text = value.strip()
            return {
                "intent": "unknown",
                "reply": text or fallback_response()["reply"],
                "product": "",
                "quantity": 0,
            }
    if not isinstance(value, dict):
        raise ValueError("Model response must be an object")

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
        "reply": reply or fallback_response()["reply"],
        "product": product,
        "quantity": max(0, quantity),
    }


def _normalize_api_base_url(value):
    value = (value or "").strip().strip("\"'")
    if not value:
        return ""
    if value.startswith(("http://", "https://")):
        return value.rstrip("/")
    return ""


def _build_provider_endpoints(base_url):
    candidates = []
    normalized = _normalize_api_base_url(base_url)
    if normalized:
        candidates.append(normalized)
        if "generativelanguage.googleapis.com" not in normalized and not normalized.endswith("/chat/completions"):
            candidates.append(normalized + "/chat/completions")

    if not normalized:
        candidates.extend([
            "https://api.openai.com/v1/chat/completions",
            "https://openrouter.ai/api/v1/chat/completions",
            "https://api.groq.com/openai/v1/chat/completions",
        ])

    seen = set()
    ordered = []
    for candidate in candidates:
        if candidate and candidate not in seen:
            seen.add(candidate)
            ordered.append(candidate)
    return ordered


def _extract_remote_content(payload):
    if not isinstance(payload, dict):
        return None

    choices = payload.get("choices") or []
    if choices and isinstance(choices[0], dict):
        message = choices[0].get("message") or {}
        content = message.get("content")
        if content is not None:
            return content

    if isinstance(payload.get("message"), dict):
        content = payload["message"].get("content")
        if content is not None:
            return content

    if payload.get("content") is not None:
        return payload.get("content")

    candidates = payload.get("candidates") or []
    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        content = candidate.get("content") or {}
        parts = content.get("parts") or []
        non_thought_texts = []
        for part in parts:
            if isinstance(part, dict) and part.get("text") is not None:
                if part.get("thought"):
                    continue
                non_thought_texts.append(part.get("text"))
            elif isinstance(part, str):
                non_thought_texts.append(part)
        if non_thought_texts:
            return "".join(non_thought_texts)
        for part in reversed(parts):
            if isinstance(part, dict) and part.get("text") is not None:
                return part.get("text")
            if isinstance(part, str):
                return part

    output = payload.get("output") or {}
    if isinstance(output, dict):
        candidates = output.get("candidates") or []
        for candidate in candidates:
            if not isinstance(candidate, dict):
                continue
            content = candidate.get("content") or {}
            parts = content.get("parts") or []
            for part in parts:
                if isinstance(part, dict) and part.get("text") is not None:
                    return part.get("text")
                if isinstance(part, str):
                    return part

    return None


def _build_google_contents(messages):
    contents = []
    for message in messages:
        role = message.get("role", "user")
        if role == "assistant":
            role = "model"
        elif role == "system":
            continue
        elif role != "user":
            role = "user"

        contents.append({
            "role": role,
            "parts": [{"text": str(message.get("content", ""))}],
        })
    return contents


def _build_google_system_instruction(messages):
    for message in messages:
        if message.get("role") == "system" and message.get("content"):
            return {"parts": [{"text": str(message["content"])}]}
    return None


def ask_ai(model, messages):
    """Ask the configured model for a schema-constrained decision, failing safely.

    This function is defensive: any unexpected exception will return the
    `fallback_response()` so the chat interface always receives a reply.
    """
    model_name = (model or "").strip().strip("\"'")
    if not model_name:
        return fallback_response()

    try:
        api_key = (os.getenv("GEMMA_API_KEY") or os.getenv("OPENAI_API_KEY") or "").strip().strip("\"'")
        api_base_url = (os.getenv("GEMMA_API_BASE_URL") or os.getenv("OPENAI_BASE_URL") or "").strip().strip("\"'")

        if api_key:
            endpoints = _build_provider_endpoints(api_base_url)
            last_error = None
            for endpoint in endpoints:
                try:
                    normalized_endpoint = endpoint
                    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
                    payload = {
                        "model": model_name,
                        "messages": messages,
                        "temperature": 0,
                        "response_format": {"type": "json_object"},
                    }

                    if "generativelanguage.googleapis.com" in endpoint:
                        normalized_endpoint = f"{endpoint}/models/{model_name}:generateContent"
                        headers = {
                            "Content-Type": "application/json",
                            "x-goog-api-key": api_key,
                        }
                        system_instruction = _build_google_system_instruction(messages)
                        payload = {
                            "model": f"models/{model_name}",
                            "contents": _build_google_contents(messages),
                            "generationConfig": {
                                "temperature": 0,
                                "maxOutputTokens": 1024,
                                "responseMimeType": "application/json",
                            },
                        }
                        if system_instruction is not None:
                            payload["systemInstruction"] = system_instruction

                    response = requests.post(normalized_endpoint, headers=headers, json=payload, timeout=60)
                    response.raise_for_status()
                    payload = response.json()
                    content = _extract_remote_content(payload)
                    if not content:
                        raise ValueError("Model response was empty")
                    return parse_response(content)
                except (requests.RequestException, ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
                    status_code = getattr(getattr(exc, "response", None), "status_code", None)
                    last_error = f"HTTP {status_code}" if status_code else type(exc).__name__
                    print(f"Remote AI request failed for {endpoint}: {last_error}")

            if last_error is not None:
                print(f"All remote AI endpoints failed; returning safe fallback. Last error: {last_error}")
                return fallback_response()

        try:
            response = ollama.chat(
                model=model_name,
                messages=messages,
                format=RESPONSE_SCHEMA,
                options={"temperature": 0},
            )
            return parse_response(response["message"]["content"])
        except (KeyError, TypeError, ValueError, json.JSONDecodeError, ollama.ResponseError) as exc:
            print(f"AI request failed safely: {exc}")
            return fallback_response()
    except Exception as exc:  # top-level catch to guarantee a response
        print(f"Unexpected error in ask_ai: {exc}")
        return fallback_response()
