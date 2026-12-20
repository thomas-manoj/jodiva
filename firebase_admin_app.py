"""Shared Firebase Admin SDK initialization (service account JSON)."""

from __future__ import annotations

import base64
import json
import logging
import os

logger = logging.getLogger(__name__)

_firebase_app = None


def firebase_admin_configured() -> bool:
    return ensure_firebase_admin()


def ensure_firebase_admin() -> bool:
    """Initialize Firebase Admin once. Returns False if credentials are missing."""
    global _firebase_app
    if _firebase_app is not None:
        return True

    try:
        import firebase_admin
        from firebase_admin import credentials
    except ImportError:
        logger.error("firebase-admin package not installed")
        return False

    cred = _load_credentials(credentials)
    if cred is None:
        logger.warning(
            "Firebase Admin disabled: set FIREBASE_SERVICE_ACCOUNT_JSON "
            "(or FIREBASE_SERVICE_ACCOUNT_JSON_B64) or FIREBASE_SERVICE_ACCOUNT file path"
        )
        return False

    try:
        options = {}
        project = os.environ.get("GOOGLE_CLOUD_PROJECT", "").strip()
        if not project:
            project = os.environ.get("FIREBASE_PROJECT_ID", "").strip()
        if project:
            options["projectId"] = project
        _firebase_app = firebase_admin.initialize_app(cred, options or None)
        logger.info("Firebase Admin initialized")
        return True
    except Exception as exc:
        logger.error("Firebase Admin init failed: %s", exc)
        return False


def _load_credentials(credentials_module):
    """Resolve service account from env JSON, base64 JSON, or file path."""
    raw_json = os.environ.get("FIREBASE_SERVICE_ACCOUNT_JSON", "").strip()
    if raw_json:
        try:
            info = json.loads(raw_json)
            return credentials_module.Certificate(info)
        except json.JSONDecodeError as exc:
            logger.error("FIREBASE_SERVICE_ACCOUNT_JSON invalid JSON: %s", exc)

    b64 = os.environ.get("FIREBASE_SERVICE_ACCOUNT_JSON_B64", "").strip()
    if b64:
        try:
            decoded = base64.b64decode(b64).decode("utf-8")
            info = json.loads(decoded)
            return credentials_module.Certificate(info)
        except Exception as exc:
            logger.error("FIREBASE_SERVICE_ACCOUNT_JSON_B64 invalid: %s", exc)

    path = os.environ.get("FIREBASE_SERVICE_ACCOUNT", "").strip().strip('"')
    if not path:
        default = os.path.join(os.path.dirname(__file__), "secrets", "firebase-service-account.json")
        if os.path.isfile(default):
            path = default

    if path and os.path.isfile(path):
        return credentials_module.Certificate(path)

    return None