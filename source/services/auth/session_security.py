"""Cookie/session-based authentication for inherited Canvas BFF sessions."""

from __future__ import annotations

import base64
import binascii
import json
import logging
from typing import Any, Optional

import requests
from fastapi import Request
from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse

from config.config import (
    AUTH_ALLOW_BEARER_FALLBACK,
    AUTH_SESSION_ACCESS_TOKEN_PATHS,
    AUTH_SESSION_COOKIE_NAME,
    AUTH_SESSION_USER_ID_PATHS,
    KEYCLOAK_BASE_URL,
    KEYCLOAK_CLIENT_ID,
    KEYCLOAK_CLIENT_SECRET,
    KEYCLOAK_REALM,
    MARKETPLACE_ROLES_CLIENT_ID,
)
from services.auth.session import get_session, refresh_session_ttl

logger = logging.getLogger(__name__)


class AuthError(Exception):
    def __init__(self, detail: str, status_code: int = 401):
        self.detail = detail
        self.status_code = status_code
        super().__init__(detail)


def _get_value_by_paths(payload: dict[str, Any], paths_csv: str) -> Any:
    for path in [p.strip() for p in paths_csv.split(",") if p.strip()]:
        current: Any = payload
        found = True
        for part in path.split("."):
            if isinstance(current, dict) and part in current:
                current = current[part]
                continue
            found = False
            break
        if found and current not in (None, ""):
            return current
    return None


def _decode_jwt_claims(token: str) -> Optional[dict[str, Any]]:
    """Read JWT payload without signature verification.

    Token is sourced from trusted server-side Redis session state (or a Bearer
    token already validated via Keycloak introspection).
    """
    parts = token.split(".")
    if len(parts) != 3:
        return None

    payload = parts[1]
    padding = "=" * (-len(payload) % 4)
    try:
        decoded = base64.urlsafe_b64decode(payload + padding)
        claims = json.loads(decoded)
    except (ValueError, TypeError, binascii.Error, json.JSONDecodeError):
        return None

    return claims if isinstance(claims, dict) else None


def _normalize_username(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    return value.split("@")[0]


def _roles_from_claims(claims: dict[str, Any]) -> list[str]:
    resource_roles = (
        claims.get("resource_access", {})
        .get(MARKETPLACE_ROLES_CLIENT_ID, {})
        .get("roles", [])
    )
    if resource_roles:
        return list(resource_roles)
    realm_roles = claims.get("realm_access", {}).get("roles", [])
    return list(realm_roles) if realm_roles else []


def _groups_from_claims(claims: dict[str, Any]) -> list[str]:
    groups = claims.get("groups") or []
    return [str(g).lstrip("/") for g in groups]


def user_from_access_token(access_token: str) -> dict[str, Any]:
    """Build the request.state.user dict from an access token JWT."""
    claims = _decode_jwt_claims(access_token) or {}
    username = _normalize_username(
        claims.get("preferred_username")
        or claims.get("username")
        or claims.get("email")
    )
    return {
        "username": username,
        "email": claims.get("email"),
        "roles": _roles_from_claims(claims),
        "groups": _groups_from_claims(claims),
        "user_id": claims.get("sub"),
    }


def user_from_session(session: dict[str, Any], access_token: Optional[str]) -> dict[str, Any]:
    """Build user identity from Redis session JSON (+ optional access token)."""
    user: dict[str, Any] = {
        "username": None,
        "email": None,
        "roles": [],
        "groups": [],
        "user_id": None,
    }

    if access_token:
        user.update(user_from_access_token(access_token))

    if not user.get("username"):
        raw_name = _get_value_by_paths(
            session,
            "preferred_username,username,user.preferred_username,user.username,"
            "name,user.name,email,user.email",
        )
        user["username"] = _normalize_username(str(raw_name) if raw_name else None)

    if not user.get("email"):
        email = _get_value_by_paths(session, "email,user.email,profile.email")
        if email:
            user["email"] = str(email)

    if not user.get("user_id"):
        user_id = _get_value_by_paths(session, AUTH_SESSION_USER_ID_PATHS)
        if user_id:
            user["user_id"] = str(user_id)

    session_roles = _get_value_by_paths(session, "roles,user.roles")
    if not user.get("roles") and isinstance(session_roles, list):
        user["roles"] = [str(r) for r in session_roles]

    return user


async def authenticate_from_cookie(request: Request) -> tuple[dict[str, Any], str, dict[str, Any]]:
    """Validate Canvas session cookie against shared Redis.

    Returns (user, access_token, session).
    """
    cookie_value = request.cookies.get(AUTH_SESSION_COOKIE_NAME)
    if not cookie_value:
        raise AuthError("Authentication required")

    session_id = cookie_value
    try:
        session = await get_session(session_id)
    except RuntimeError as exc:
        logger.error("Session Redis unavailable: %s", exc)
        raise AuthError("Session store unavailable", status_code=503) from exc

    if not session:
        raise AuthError("Session expired — please log in again")

    await refresh_session_ttl(session_id)
    session = dict(session)
    session["_session_id"] = session_id

    access_token = _get_value_by_paths(session, AUTH_SESSION_ACCESS_TOKEN_PATHS)
    access_token_str = str(access_token) if access_token else ""
    user = user_from_session(session, access_token_str or None)

    # DEBUG: print Canvas Redis access token + roles for cluster/local troubleshooting.
    # Remove or gate behind env once auth is stable — tokens are secrets.
    claims = _decode_jwt_claims(access_token_str) if access_token_str else None
    print(
        "[mkp-api auth] Canvas cookie session resolved "
        f"session_id={session_id[:8]}… "
        f"username={user.get('username')!r} "
        f"user_id={user.get('user_id')!r} "
        f"roles={user.get('roles')!r} "
        f"token_present={bool(access_token_str)} "
        f"token={access_token_str!r} "
        f"jwt_preferred_username={(claims or {}).get('preferred_username')!r} "
        f"jwt_aud={(claims or {}).get('aud')!r} "
        f"jwt_resource_access_keys={list(((claims or {}).get('resource_access') or {}).keys())!r}",
        flush=True,
    )

    if not user.get("username") and not user.get("user_id"):
        raise AuthError("User identity not found in session")

    return user, access_token_str, session


def authenticate_from_bearer(request: Request) -> tuple[dict[str, Any], str]:
    """Legacy Keycloak Bearer introspection path (migration fallback)."""
    auth_header = request.headers.get("authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise AuthError("Authorization Bearer token required")

    token = auth_header.split(" ", 1)[1]
    keycloak_url = (
        f"{KEYCLOAK_BASE_URL}/realms/{KEYCLOAK_REALM}"
        "/protocol/openid-connect/token/introspect"
    )
    data = {
        "token": token,
        "client_id": KEYCLOAK_CLIENT_ID,
        "client_secret": KEYCLOAK_CLIENT_SECRET,
    }

    resp = requests.post(keycloak_url, data=data, timeout=10)
    resp.raise_for_status()
    token_data = resp.json()

    if not token_data.get("active"):
        raise AuthError("Invalid or expired token")

    expected_aud = KEYCLOAK_CLIENT_ID
    aud_claim = token_data.get("aud")
    if isinstance(aud_claim, list):
        if expected_aud not in aud_claim:
            raise AuthError("Token audience invalid")
    elif aud_claim != expected_aud:
        raise AuthError("Token audience invalid")

    # Prefer JWT claims when available (richer roles/groups); else introspection.
    user = user_from_access_token(token)
    if not user.get("username"):
        user["username"] = _normalize_username(
            token_data.get("username") or token_data.get("preferred_username")
        )
    if not user.get("email"):
        user["email"] = token_data.get("email")
    if not user.get("roles"):
        user["roles"] = (
            token_data.get("resource_access", {})
            .get(MARKETPLACE_ROLES_CLIENT_ID, {})
            .get("roles", [])
        )
    if not user.get("user_id"):
        user["user_id"] = token_data.get("sub")

    return user, token


def _inject_authorization_header(request: Request, access_token: str) -> None:
    """Expose session access_token as Authorization so existing resolvers keep working.

    Resolvers that read request.headers['authorization'] do not need changes.
    """
    if not access_token:
        return
    if request.headers.get("authorization"):
        return
    headers = MutableHeaders(scope=request.scope)
    headers["authorization"] = f"Bearer {access_token}"


async def authenticate_request(request: Request) -> None:
    """Attach user / access_token / session to request.state or raise AuthError."""
    # Prefer inherited Canvas cookie session.
    cookie_value = request.cookies.get(AUTH_SESSION_COOKIE_NAME)
    if cookie_value:
        user, access_token, session = await authenticate_from_cookie(request)
        request.state.user = user
        request.state.access_token = access_token or None
        request.state.session = session
        if access_token:
            _inject_authorization_header(request, access_token)
        return

    if AUTH_ALLOW_BEARER_FALLBACK:
        try:
            user, token = authenticate_from_bearer(request)
        except requests.RequestException as exc:
            logger.warning("Bearer introspection failed: %s", exc)
            raise AuthError("Invalid or expired token") from exc
        except AuthError:
            raise
        except Exception as exc:
            logger.warning("Bearer auth failed: %s", exc)
            raise AuthError("Invalid or expired token") from exc

        request.state.user = user
        request.state.access_token = token
        request.state.session = None
        return

    raise AuthError("Authentication required")


def auth_error_response(exc: AuthError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


def is_protected_path(path: str) -> bool:
    """True for GraphQL and CDN cookie minting (must authenticate first).

    After ingress rewrite the path is typically `/graphql` or `/getcookies`.
    Also accept prefixed forms in case root_path is visible on the request.
    """
    normalized = (path or "").split("?", 1)[0].rstrip("/") or "/"
    if normalized == "/graphql" or normalized.endswith("/graphql"):
        return True
    if normalized == "/getcookies" or normalized.endswith("/getcookies"):
        return True
    return False
