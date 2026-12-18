"""Shared Firebase Admin SDK initialization (service account JSON)."""

from __future__ import annotations

import logging
import os

logger = logging.getLogger(__name__)

_firebase_app = None


def ensure_firebase_admin() -> bool:
    """Initialize Firebase Admin once. Returns False if credentials are missing."""
    global _firebase_app
    if _firebase_app is not None:
        return True

    path = os.environ.get("FIREBASE_SERVICE_ACCOUNT", "").strip().strip('"')
    if not path:
        default = (
            os.path.join(os.path.dirname(__file__), "secrets", "firebase-service-account.json")
        )
        if os.path.isfile(default):
            path = default

    if not path or not os.path.isfile(path):
        logger.warning(
            "FIREBASE_SERVICE_ACCOUNT not set or file missing; Firebase Admin disabled"
        )
        return False

    try:
        import firebase_admin
        from firebase_admin import credentials

        cred = credentials.Certificate(path)
        options = {}
        project = os.environ.get("GOOGLE_CLOUD_PROJECT", "").strip()
        if project:
            options["projectId"] = project
        _firebase_app = firebase_admin.initialize_app(cred, options or None)
        return True
    except Exception as exc:
        logger.error("Firebase Admin init failed: %s", exc)
        return False