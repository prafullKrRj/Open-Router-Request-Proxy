"""
Google Play Integrity token verification.
In DEBUG mode, returns a mock success response.
"""

import json
import logging
import httpx
from django.conf import settings

logger = logging.getLogger(__name__)

INTEGRITY_API_URL = (
    "https://playintegrity.googleapis.com/v1/{}:decodeIntegrityToken"
)


async def _get_access_token() -> str:
    """
    Get Google OAuth2 access token from service account.
    In production, use google-auth library. This is a minimal implementation.
    """
    # For production: pip install google-auth and use:
    # from google.oauth2 import service_account
    # credentials = service_account.Credentials.from_service_account_file(
    #     settings.GOOGLE_SERVICE_ACCOUNT_JSON,
    #     scopes=["https://www.googleapis.com/auth/playintegrity"]
    # )
    # credentials.refresh(google.auth.transport.requests.Request())
    # return credentials.token
    raise NotImplementedError(
        "Implement OAuth2 token flow with google-auth library for production. "
        "Set DEBUG=true to bypass integrity checks during development."
    )


async def verify_integrity(
    integrity_token: str, nonce: str, client: httpx.AsyncClient
) -> dict:
    """
    Decode and verify a Play Integrity token.
    Returns the token payload on success, raises on failure.
    """
    # --- DEBUG bypass ---
    if settings.DEBUG:
        logger.info("DEBUG mode: bypassing Play Integrity check")
        return {
            "requestDetails": {"nonce": nonce},
            "appIntegrity": {"appRecognitionVerdict": "PLAY_RECOGNIZED"},
            "deviceIntegrity": {
                "deviceRecognitionVerdict": ["MEETS_DEVICE_INTEGRITY"]
            },
            "accountDetails": {"appLicensingVerdict": "LICENSED"},
        }

    # --- Production flow ---
    access_token = await _get_access_token()
    url = INTEGRITY_API_URL.format(settings.ANDROID_PACKAGE_NAME)

    resp = await client.post(
        url,
        json={"integrity_token": integrity_token},
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=5.0,
    )
    resp.raise_for_status()
    payload = resp.json().get("tokenPayloadExternal", {})

    # Verify verdicts
    app_verdict = (
        payload.get("appIntegrity", {}).get("appRecognitionVerdict", "")
    )
    device_verdicts = (
        payload.get("deviceIntegrity", {}).get("deviceRecognitionVerdict", [])
    )

    if app_verdict != "PLAY_RECOGNIZED":
        raise IntegrityError(f"App not recognized: {app_verdict}")

    if "MEETS_DEVICE_INTEGRITY" not in device_verdicts:
        raise IntegrityError(f"Device integrity failed: {device_verdicts}")

    return payload


class IntegrityError(Exception):
    pass
