import os
import httpx

DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "qwen/qwen3.8-27b:free"


def _request_completion(
    base_url: str,
    api_key: str,
    model: str,
    messages: list[dict[str, str]],
    json_mode: bool,
    temperature: float,
) -> str:
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "X-Title": "RecallMind Content Service",
    }
    payload: dict = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    with httpx.Client(timeout=60.0) as client:
        response = client.post(
            f"{base_url}/chat/completions",
            headers=headers,
            json=payload,
        )
        response.raise_for_status()
        data = response.json()

    return data["choices"][0]["message"]["content"].strip()


def generate_text(
    prompt: str,
    system_prompt: str = "You are RecallMind, a helpful learning assistant.",
    json_mode: bool = True,
    temperature: float = 0.3,
) -> str:
    base_url = (os.getenv("QWEN_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
    api_key = os.getenv("QWEN_API_KEY")
    primary_model = os.getenv("QWEN_MODEL") or DEFAULT_MODEL
    fallback_model = os.getenv("QWEN_FALLBACK_MODEL")

    if not api_key:
        raise RuntimeError("Missing QWEN_API_KEY in .env")

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": prompt},
    ]

    try:
        return _request_completion(
            base_url, api_key, primary_model, messages, json_mode, temperature
        )
    except httpx.HTTPStatusError:
        if fallback_model and fallback_model != primary_model:
            return _request_completion(
                base_url, api_key, fallback_model, messages, json_mode, temperature
            )
        raise