from __future__ import annotations

import logging
from typing import Optional

import requests

from config.config import (
    KEYCLOAK_BASE_URL,
    KEYCLOAK_CLIENT_ID,
    KEYCLOAK_CLIENT_SECRET,
    KEYCLOAK_EXCHANGE_CLIENT_ID,
    KEYCLOAK_EXCHANGE_CLIENT_SECRET,
    KEYCLOAK_REALM,
    KEYCLOAK_TOKEN_EXCHANGE_AUDIENCE,
)

logger = logging.getLogger(__name__)


def exchange_token_for_access(
    access_token: str,
    audience: Optional[str] = None,
) -> Optional[str]:
    """Exchange subject access token for a token targeted at ``audience``.

    Returns the new access_token string, or None on failure.
    """
    if not access_token:
        return None

    if not KEYCLOAK_BASE_URL or not KEYCLOAK_REALM:
        logger.error("Token exchange skipped: KEYCLOAK_BASE_URL/REALM not configured")
        return None

    target_audience = (
        (audience or KEYCLOAK_TOKEN_EXCHANGE_AUDIENCE or KEYCLOAK_CLIENT_ID or "")
        .strip()
    )
    if not target_audience:
        logger.error("Token exchange skipped: no audience configured")
        return None

    client_id = (KEYCLOAK_EXCHANGE_CLIENT_ID or KEYCLOAK_CLIENT_ID or "").strip()
    client_secret = (
        KEYCLOAK_EXCHANGE_CLIENT_SECRET or KEYCLOAK_CLIENT_SECRET or ""
    ).strip()
    if not client_id or not client_secret:
        logger.error(
            "Token exchange skipped: exchange client credentials missing "
            "(KEYCLOAK_EXCHANGE_CLIENT_ID/SECRET or KEYCLOAK_CLIENT_ID/SECRET)"
        )
        return None

    token_url = (
        f"{KEYCLOAK_BASE_URL.rstrip('/')}/realms/{KEYCLOAK_REALM}"
        "/protocol/openid-connect/token"
    )
    data = {
        "client_id": client_id,
        "client_secret": client_secret,
        "subject_token": access_token,
        "subject_token_type": "urn:ietf:params:oauth:token-type:access_token",
        "scope": "openid roles",
        "audience": target_audience,
        "grant_type": "urn:ietf:params:oauth:grant-type:token-exchange",
    }

    try:
        resp = requests.post(
            token_url,
            data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=30,
        )
        if not resp.ok:
            logger.error(
                "Token exchange failed: status=%s client_id=%s audience=%s body=%s",
                resp.status_code,
                client_id,
                target_audience,
                resp.text[:500],
            )
            return None
        return resp.json().get("access_token")
    except Exception as exc:
        logger.error("Token exchange request failed: %s", exc)
        return None
