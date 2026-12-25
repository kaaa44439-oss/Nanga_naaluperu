import math
import os
import httpx

DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_EMBEDDING_MODEL = "qwen/qwen3-embedding-8b"
DEFAULT_EMBEDDING_DIM = 1024


def _normalize(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vector))
    if norm == 0:
        return vector
    return [x / norm for x in vector]


def _fit_dimension(vector: list[float], target_dim: int) -> list[float]:
    """Slice and L2-normalize (valid for MRL models like Qwen3-Embedding)."""
    if target_dim and len(vector) > target_dim:
        return _normalize(vector[:target_dim])
    return vector


def embed_texts(texts: list[str]) -> list[list[float]]:
    cleaned = [t.strip() for t in texts if t and t.strip()]
    if not cleaned:
        raise ValueError("At least one non-empty text is required for embedding")

    base_url = (
        os.getenv("EMBEDDING_BASE_URL")
        or os.getenv("QWEN_BASE_URL")
        or DEFAULT_BASE_URL
    ).rstrip("/")
    api_key = os.getenv("EMBEDDING_API_KEY") or os.getenv("QWEN_API_KEY")
    model = os.getenv("EMBEDDING_MODEL") or DEFAULT_EMBEDDING_MODEL
    target_dim = int(os.getenv("EMBEDDING_DIM", str(DEFAULT_EMBEDDING_DIM)))

    if not api_key:
        raise RuntimeError("Missing QWEN_API_KEY (or EMBEDDING_API_KEY) in .env")

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "input": cleaned,
        "encoding_format": "float",
    }

    with httpx.Client(timeout=30.0) as client:
        response = client.post(
            f"{base_url}/embeddings",
            headers=headers,
            json=payload,
        )
        response.raise_for_status()
        data = response.json()

    items = sorted(data["data"], key=lambda item: item["index"])
    return [_fit_dimension(item["embedding"], target_dim) for item in items]


def embed_text(text: str) -> list[float]:
    if not text or not text.strip():
        raise ValueError("Text is required for embedding")
    return embed_texts([text])[0]