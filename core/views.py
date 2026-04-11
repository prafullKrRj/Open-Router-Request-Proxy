from django.shortcuts import render

# Create your views here.
"""
Async API views. All request handling is non-blocking.
"""

import logging
from django.http import JsonResponse
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from django.views import View
from asgiref.sync import sync_to_async

from .services import integrity, openrouter, nonce, ratelimit

logger = logging.getLogger(__name__)


def _get_client_ip(request) -> str:
    """Extract client IP, respecting X-Forwarded-For behind a proxy."""
    xff = request.META.get("HTTP_X_FORWARDED_FOR")
    if xff:
        return xff.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "unknown")


def _error(msg: str, status: int = 400) -> JsonResponse:
    return JsonResponse({"error": msg}, status=status)


class HealthView(View):
    """GET /api/health/ — zero-dep liveness probe."""

    async def get(self, request):
        return JsonResponse({"status": "ok"})


class NonceView(View):
    """GET /api/nonce/ — generate a fresh nonce for the client."""

    async def get(self, request):
        ip = _get_client_ip(request)
        if not ratelimit.limiter.is_allowed(f"nonce:{ip}"):
            return _error("Rate limit exceeded", 429)
        n = nonce.nonce_store.generate()
        return JsonResponse({"nonce": n})


@method_decorator(csrf_exempt, name="dispatch")
class ChatView(View):
    """POST /api/chat/ — proxy chat to OpenRouter."""

    async def post(self, request):
        # Rate limit
        ip = _get_client_ip(request)
        if not ratelimit.limiter.is_allowed(f"chat:{ip}"):
            return _error("Rate limit exceeded", 429)

        # Parse body
        import json

        try:
            body = json.loads(request.body)
        except (json.JSONDecodeError, ValueError):
            return _error("Invalid JSON body")

        message = body.get("message", "").strip()
        integrity_token = body.get("integrity_token", "")
        nonce_val = body.get("nonce", "")
        model = body.get("model")  # optional override

        if not message:
            return _error("'message' is required")
        if not integrity_token or not nonce_val:
            return _error("'integrity_token' and 'nonce' are required")

        # Validate nonce (one-time use)
        if not nonce.nonce_store.validate(nonce_val):
            return _error("Invalid or expired nonce", 403)

        # Verify Play Integrity
        try:
            client = openrouter.get_client()
            await integrity.verify_integrity(integrity_token, nonce_val, client)
        except integrity.IntegrityError as e:
            logger.warning("Integrity check failed: %s", e)
            return _error("Integrity verification failed", 403)
        except Exception as e:
            logger.error("Integrity check error: %s", e)
            return _error("Integrity verification error", 500)

        # Forward to OpenRouter
        try:
            result = await openrouter.chat(message, model=model)
            return JsonResponse(result)
        except Exception as e:
            logger.error("OpenRouter chat error: %s", e)
            return _error("Upstream API error", 502)


@method_decorator(csrf_exempt, name="dispatch")
class ImageView(View):
    """POST /api/image/ — proxy image generation to OpenRouter."""

    async def post(self, request):
        # Rate limit
        ip = _get_client_ip(request)
        if not ratelimit.limiter.is_allowed(f"image:{ip}"):
            return _error("Rate limit exceeded", 429)

        import json

        try:
            body = json.loads(request.body)
        except (json.JSONDecodeError, ValueError):
            return _error("Invalid JSON body")

        prompt = body.get("prompt", "").strip()
        integrity_token = body.get("integrity_token", "")
        nonce_val = body.get("nonce", "")
        model = body.get("model")

        if not prompt:
            return _error("'prompt' is required")
        if not integrity_token or not nonce_val:
            return _error("'integrity_token' and 'nonce' are required")

        if not nonce.nonce_store.validate(nonce_val):
            return _error("Invalid or expired nonce", 403)

        try:
            client = openrouter.get_client()
            await integrity.verify_integrity(integrity_token, nonce_val, client)
        except integrity.IntegrityError as e:
            logger.warning("Integrity check failed: %s", e)
            return _error("Integrity verification failed", 403)
        except Exception as e:
            logger.error("Integrity check error: %s", e)
            return _error("Integrity verification error", 500)

        try:
            result = await openrouter.generate_image(prompt, model=model)
            return JsonResponse(result)
        except Exception as e:
            logger.error("OpenRouter image error: %s", e)
            return _error("Upstream API error", 502)
