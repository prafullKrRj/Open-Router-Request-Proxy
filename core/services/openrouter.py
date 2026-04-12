"""
Async OpenRouter API client with connection pooling.
Single shared httpx.AsyncClient per process.
"""

import logging
import httpx
from django.conf import settings

logger = logging.getLogger(__name__)

OPENROUTER_BASE = "https://openrouter.ai/api/v1"
CHAT_URL = f"{OPENROUTER_BASE}/chat/completions"
IMAGE_URL = f"{OPENROUTER_BASE}/chat/completions"  # image models also use chat completions

# Default models (override via request body if needed)
DEFAULT_CHAT_MODEL = "openai/gpt-4o-mini"
DEFAULT_IMAGE_MODEL = "google/gemini-2.5-flash-image"

# Module-level client — initialized lazily
_client: httpx.AsyncClient | None = None


def get_client() -> httpx.AsyncClient:
    """Get or create the shared async HTTP client."""
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(
            timeout=httpx.Timeout(60.0, connect=10.0),
            limits=httpx.Limits(
                max_connections=200,
                max_keepalive_connections=50,
            ),
            headers={
                "Authorization": f"Bearer {settings.OPENROUTER_API_KEY}",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://yourapp.com",  # Required by OpenRouter
                "X-Title": "YourApp",
            },
        )
    return _client


async def chat(message: str, model: str | None = None) -> dict:
    """Send a chat completion request."""
    client = get_client()
    payload = {
        "model": model or DEFAULT_CHAT_MODEL,
        "messages": [{"role": "user", "content": message}],
    }
    resp = await client.post(CHAT_URL, json=payload)
    resp.raise_for_status()
    data = resp.json()

    # Extract the reply text
    choices = data.get("choices", [])
    if not choices:
        return {"reply": "", "usage": data.get("usage", {})}

    return {
        "reply": choices[0].get("message", {}).get("content", ""),
        "model": data.get("model", ""),
        "usage": data.get("usage", {}),
    }


async def generate_image(prompt: str, model: str | None = None) -> dict:
    """
    Generate an image via OpenRouter.
    Most image models on OpenRouter use the chat completions format
    with the model handling image generation internally.
    """
    client = get_client()
    payload = {
        "model": model or DEFAULT_IMAGE_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "modalities": ["image", "text"],
    }
    resp = await client.post(IMAGE_URL, json=payload)
    resp.raise_for_status()
    data = resp.json()

    choices = data.get("choices", [])
    if not choices:
        return {"result": None, "usage": data.get("usage", {})}

    message = choices[0].get("message", {})
    images = message.get("images")
    
    # Check if the response includes the newer format with Base64 image URLs
    if images and isinstance(images, list) and len(images) > 0:
        image_url = images[0].get("image_url", {}).get("url", "")
        if image_url:
            return {
                "result": image_url,
                "model": data.get("model", ""),
                "usage": data.get("usage", {}),
            }

    # Fallback to standard content extraction if no images array is found
    content = message.get("content", "")
    return {
        "result": content,
        "model": data.get("model", ""),
        "usage": data.get("usage", {}),
    }


async def close_client():
    """Shutdown hook."""
    global _client
    if _client and not _client.is_closed:
        await _client.aclose()
        _client = None
