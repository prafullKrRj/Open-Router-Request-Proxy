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
    In DEBUG mode, token verification is bypassed.
    """
    import os

    debug_value = os.getenv("DEBUG", str(settings.DEBUG)).strip().lower()
    if debug_value in {"1", "true", "yes", "on"}:
        raise NotImplementedError(
                "Play Integrity verification is disabled in DEBUG mode."
        )

    try:
        from google.auth.transport.requests import Request
        from google.oauth2 import service_account
    except ImportError as exc:
        raise RuntimeError(
            "google-auth is required for Play Integrity verification in production."
        ) from exc

    service_account_file = getattr(settings, "GOOGLE_SERVICE_ACCOUNT_JSON", None)
    if not service_account_file:
        raise RuntimeError("GOOGLE_SERVICE_ACCOUNT_JSON is not configured.")

    credentials = service_account.Credentials.from_service_account_file(
        service_account_file,
        scopes=["https://www.googleapis.com/auth/playintegrity"],
    )
    credentials.refresh(Request())

    if not credentials.token:
        raise RuntimeError("Failed to obtain a Google OAuth2 access token.")

    return credentials.token


async def verify_integrity(
    integrity_token: str, nonce: str, client: httpx.AsyncClient
) -> dict:
    """
    Decode and verify a Play Integrity token.
    Returns the token payload on success, raises on failure.
    Validates that the app package is in the allowed list of packages.
    """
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

    # Validate that at least one package is configured
    allowed_packages = getattr(settings, "ANDROID_PACKAGE_NAMES", [])
    if not allowed_packages:
        raise RuntimeError(
            "No Android packages configured. Set ANDROID_PACKAGE_NAMES or ANDROID_PACKAGE_NAME env variable."
        )

    access_token = await _get_access_token()

    app_verdict = None
    device_verdicts = None
    package_verified = None

    # Try verification against each allowed package
    for package_name in allowed_packages:
        url = INTEGRITY_API_URL.format(package_name)
        try:
            resp = await client.post(
                url,
                json={"integrity_token": integrity_token},
                headers={"Authorization": f"Bearer {access_token}"},
                timeout=5.0,
            )
            resp.raise_for_status()
            payload = resp.json().get("tokenPayloadExternal", {})

            app_verdict = (
                payload.get("appIntegrity", {}).get("appRecognitionVerdict", "")
            )
            device_verdicts = (
                payload.get("deviceIntegrity", {}).get("deviceRecognitionVerdict", [])
            )

            # Verify app is recognized
            if app_verdict != "PLAY_RECOGNIZED":
                logger.warning(
                    f"App not recognized for package {package_name}: {app_verdict}"
                )
                continue

            # Verify device integrity
            if "MEETS_DEVICE_INTEGRITY" not in device_verdicts:
                logger.warning(
                    f"Device integrity failed for package {package_name}: {device_verdicts}"
                )
                continue

            # Success - token is valid for this package
            package_verified = package_name
            logger.info(f"Integrity verified for package: {package_name}")
            return payload

        except httpx.HTTPError as e:
            logger.warning(
                f"Integrity verification failed for package {package_name}: {e}"
            )
            continue

    # If we reach here, token didn't verify for any allowed package
    if package_verified is None:
        if app_verdict and app_verdict != "PLAY_RECOGNIZED":
            raise IntegrityError(f"App not recognized: {app_verdict}")
        if device_verdicts and "MEETS_DEVICE_INTEGRITY" not in device_verdicts:
            raise IntegrityError(f"Device integrity failed: {device_verdicts}")
        raise IntegrityError(
            f"Token could not be verified for any of the allowed packages: {allowed_packages}"
        )

    return payload


class IntegrityError(Exception):
    pass
