from __future__ import annotations

import base64
import hashlib
import ipaddress
import os
import secrets
import time
import httpx
import json
from typing import Any, Dict, List, Optional, Tuple, Union
from urllib.parse import urlparse
from cryptography.fernet import Fernet
from schemas.mcpClientSchema import OAuthTokenRecord
from config.config import FERNET_KEY

TOKEN_KEY_PREFIX = "marketplace:mcp:oauth:tokens:"          # per-user token store namespace

CLIENT_NAME = "FastMCP Broker"
GRANT_TYPES = ["authorization_code", "refresh_token"]
RESPONSE_TYPES = ["code"]
HTTP_TIMEOUT = httpx.Timeout(10.0, connect=5.0)
_USER_AGENT = {"User-Agent": "fastmcp-broker/1.0"}
REFRESH_SKEW_SECONDS = 150        # refresh if the token expires within this window
REFRESH_EXPIRY_SKEW_SECONDS = 30  # margin before we call the refresh token itself dead

# Redis key namespaces
DCR_KEY_PREFIX = "marketplace:mcp:oauth:dcr:"        # per authorization-server (issuer); shared across users
STATE_KEY_PREFIX = "marketplace:mcp:oauth:state:"    # per in-flight authorization; short TTL
STATE_TTL_SECONDS = 600                   # 10 minutes to complete the browser leg
_LOCK_TTL_SECONDS = 60           # lock auto-expires so a crashed holder can't wedge a user
_LOCK_BLOCKING_TIMEOUT = 30      # how long a waiter blocks for the lock



def normalize_server_url(raw: str) -> str:
    if not raw or not raw.strip():
        raise Exception("server_url is required.")
    url = raw.strip().rstrip("/")
    parsed = urlparse(url)
    if parsed.scheme not in ("https") or not parsed.netloc:
        raise Exception("server_url must be an absolute https URL.")

    host = parsed.hostname or ""
    is_local = host in ("localhost", "127.0.0.1", "::1")
    # Require TLS except for local development hosts.
    if parsed.scheme != "https" and not is_local:
        raise Exception(400, "server_url must use https.")
    # Minimal SSRF guard: refuse obviously-internal literal IPs.
    _reject_internal_ip(host)
    return url


def _reject_internal_ip(host: str) -> None:
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return  # hostname, not a literal IP
    if host in ("127.0.0.1", "::1"):
        return  # allowed local dev
    if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
        raise Exception(400, "server_url points to a disallowed internal address.")


def generate_pkce_pair() -> Tuple[str, str]:
    """Return (code_verifier, code_challenge) using S256."""
    verifier = base64.urlsafe_b64encode(os.urandom(32)).rstrip(b"=").decode("ascii")
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def generate_state() -> str:
    return secrets.token_urlsafe(32)


def normalize_scopes(scopes: Optional[Union[str, List[str]]]) -> str:
    if scopes is None:
        return ""
    if isinstance(scopes, str):
        return scopes.strip()
    return " ".join(s.strip() for s in scopes if s and s.strip())

async def _get_json(client: httpx.AsyncClient, url: str) -> Optional[Dict[str, Any]]:
    try:
        resp = await client.get(url, headers=_USER_AGENT, follow_redirects=True)
    except httpx.HTTPError as exc:
        print(f"Discovery GET failed for {url}: {exc}")
        return None
    if resp.status_code != 200:
        return None
    try:
        return resp.json()
    except ValueError:
        return None


async def _discover_protected_resource(
    client: httpx.AsyncClient, server_url: str
) -> Optional[Dict[str, Any]]:
    """RFC 9728: find the MCP server's protected-resource metadata -> authorization_servers."""
    parsed = urlparse(server_url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    path = parsed.path.rstrip("/")

    candidates: List[str] = []
    if path:
        candidates.append(f"{origin}/.well-known/oauth-protected-resource{path}")
    candidates.append(f"{origin}/.well-known/oauth-protected-resource")

    for url in candidates:
        data = await _get_json(client, url)
        if data and data.get("authorization_servers"):
            return data
    return None


async def _discover_auth_server(
    client: httpx.AsyncClient, issuer: str
) -> Optional[Dict[str, Any]]:
    """RFC 8414 / OIDC discovery for the authorization server's metadata."""
    parsed = urlparse(issuer)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    path = parsed.path.rstrip("/")

    candidates: List[str] = []
    if path:
        # Path-aware (RFC 8414) then OIDC-style path-suffix.
        candidates.append(f"{origin}/.well-known/oauth-authorization-server{path}")
        candidates.append(f"{origin}/.well-known/openid-configuration{path}")
        candidates.append(f"{issuer.rstrip('/')}/.well-known/openid-configuration")
    candidates.append(f"{origin}/.well-known/oauth-authorization-server")
    candidates.append(f"{origin}/.well-known/openid-configuration")

    seen: set = set()
    for url in candidates:
        if url in seen:
            continue
        seen.add(url)
        data = await _get_json(client, url)
        if data and data.get("authorization_endpoint") and data.get("token_endpoint"):
            return data
    return None


async def resolve_auth_metadata(
    client: httpx.AsyncClient, server_url: str
) -> Tuple[str, Dict[str, Any]]:
    """
    Resolve (issuer, auth_server_metadata) for an MCP server.

    Preferred path: protected-resource metadata -> issuer -> auth-server metadata.
    Fallback: some MCP servers act as their own auth server, so try discovery
    directly against the server origin.
    """
    pr = await _discover_protected_resource(client, server_url)
    if pr:
        servers = pr.get("authorization_servers") or []
        if servers:
            issuer = servers[0]
            meta = await _discover_auth_server(client, issuer)
            if meta:
                return meta.get("issuer", issuer), meta

    # Fallback: treat the server's own origin as the authorization server.
    parsed = urlparse(server_url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    meta = await _discover_auth_server(client, origin)
    if meta:
        return meta.get("issuer", origin), meta

    raise Exception("Could not discover OAuth authorization server metadata for this MCP server.")


# --- Dynamic Client Registration (cached per issuer) -----------------------

def _registration_still_valid(rec: Dict[str, Any]) -> bool:
    exp = rec.get("client_secret_expires_at")
    if not exp:  # 0 or missing => does not expire
        return True
    return int(exp) > int(time.time()) + 60


async def get_or_register_client(
    client: httpx.AsyncClient,
    redis_client,
    issuer: str,
    metadata: Dict[str, Any],
    redirect_uri: str,
    scopes_str: str,
) -> Dict[str, Any]:
    """
    Return a DCR client registration for this issuer, registering + caching if needed.

    The registration identifies the *broker* to the authorization server and is
    shared across all users of that server. Cached under marketplace:mcp:oauth:dcr:{issuer}.
    """
    key = f"{DCR_KEY_PREFIX}{issuer}"

    cached = await redis_client.get(key)
    if cached:
        rec = json.loads(cached)
        # If the callback URL changed since registration, the cached client won't
        # have it registered — force re-registration in that case.
        if _registration_still_valid(rec) and redirect_uri in (rec.get("redirect_uris") or [redirect_uri]):
            return rec

    registration_endpoint = metadata.get("registration_endpoint")
    if not registration_endpoint:
        raise Exception("This authorization server does not support Dynamic Client Registration.")

    supported_methods = metadata.get("token_endpoint_auth_methods_supported") or []
    auth_method = "client_secret_post" if "client_secret_post" in supported_methods else "none"

    body: Dict[str, Any] = {
        "client_name": CLIENT_NAME,
        "redirect_uris": [redirect_uri],
        "grant_types": GRANT_TYPES,
        "response_types": RESPONSE_TYPES,
        "token_endpoint_auth_method": auth_method,
    }
    if scopes_str:
        body["scope"] = scopes_str

    try:
        resp = await client.post(registration_endpoint, json=body, headers=_USER_AGENT)
    except httpx.HTTPError as exc:
        raise Exception(f"Dynamic Client Registration request failed: {exc}") from exc

    if resp.status_code not in (200, 201):
        raise Exception(f"Dynamic Client Registration was rejected (HTTP {resp.status_code}).")

    try:
        data = resp.json()
    except ValueError as exc:
        raise Exception("Dynamic Client Registration returned a non-JSON response.") from exc

    client_id = data.get("client_id")
    if not client_id:
        raise Exception("Dynamic Client Registration did not return a client_id.")

    rec = {
        "client_id": client_id,
        "client_secret": data.get("client_secret"),  # None for public/PKCE clients
        "token_endpoint_auth_method": data.get("token_endpoint_auth_method", auth_method),
        "client_secret_expires_at": data.get("client_secret_expires_at", 0),
        "registration_client_uri": data.get("registration_client_uri"),
        "redirect_uris": data.get("redirect_uris", [redirect_uri]),
    }

    await _cache_registration(redis_client, key, rec)
    return rec


async def _cache_registration(redis_client, key: str, rec: Dict[str, Any]) -> None:

    payload = json.dumps(rec)
    exp = rec.get("client_secret_expires_at")
    if exp and int(exp) > 0:
        ttl = int(exp) - int(time.time()) - 60
        if ttl > 0:
            await redis_client.set(key, payload, ex=ttl)
            return
    await redis_client.set(key, payload)  # no expiry

 
def _get_fernet() -> Fernet:
    key = FERNET_KEY
    if not key:
        raise Exception("FERNET_KEY is not configured on the broker.")
    try:
        return Fernet(key.encode("ascii") if isinstance(key, str) else key)
    except Exception as exc:  # noqa: BLE001
        raise Exception(
            "FERNET_KEY is not a valid urlsafe-base64 Fernet key."
        )
 
 
def token_store_key(user_id: str, server_url: str) -> str:
    """Per-user, per-server key. user_id stays in the clear so a user's
    connections are discoverable via SCAN marketplace:mcp:oauth:tokens:{user_id}:* later."""
    digest = hashlib.sha256(server_url.encode("utf-8")).hexdigest()
    return f"{TOKEN_KEY_PREFIX}{user_id}:{digest}"
 
 
async def get_client_secret_for_issuer(
    redis_client, issuer: str
) -> Tuple[Optional[str], Optional[str]]:
    """Look up (client_secret, token_endpoint_auth_method) from the cached DCR
    record. Secret is None for public/PKCE clients."""
    raw = await redis_client.get(f"{DCR_KEY_PREFIX}{issuer}")
    if not raw:
        return None, None
    rec = json.loads(raw)
    return rec.get("client_secret"), rec.get("token_endpoint_auth_method")
 
 
async def exchange_code_for_tokens(
    client: httpx.AsyncClient,
    *,
    token_endpoint: str,
    code: str,
    code_verifier: str,
    client_id: str,
    client_secret: Optional[str],
    auth_method: Optional[str],
    redirect_uri: str,
    resource: str,
) -> Dict[str, Any]:
    """Exchange an authorization code for tokens (PKCE + RFC 8707 resource)."""
    data: Dict[str, Any] = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
        "code_verifier": code_verifier,
        "client_id": client_id,
        "resource": resource,
    }
    auth = None
    if client_secret:
        if auth_method == "client_secret_basic":
            auth = (client_id, client_secret)          # HTTP Basic
        else:
            data["client_secret"] = client_secret       # client_secret_post (default)
 
    try:
        resp = await client.post(token_endpoint, data=data, auth=auth, headers=_USER_AGENT)
    except httpx.HTTPError as exc:
        raise Exception(f"Token exchange request failed: {exc}")
 
    if resp.status_code != 200:
        detail = ""
        try:
            body = resp.json()
            detail = f": {body.get('error')}" if isinstance(body, dict) else ""
        except ValueError:
            pass
        raise Exception(f"Token exchange was rejected (HTTP {resp.status_code}){detail}.")
 
    try:
        return resp.json()
    except ValueError as exc:
        raise Exception("Token endpoint returned a non-JSON response.")
 
 
async def store_token_record(redis_client, record: OAuthTokenRecord) -> None:
    """Fernet-encrypt and persist the token record. No TTL — the record's
    lifecycle is governed by the refresh token, which Phase 3 rotates in place."""
    fernet = _get_fernet()
    plaintext = record.model_dump_json().encode("utf-8")  # pydantic v2
    ciphertext = fernet.encrypt(plaintext).decode("ascii")
    await redis_client.set(token_store_key(record.user_id, record.server_url), ciphertext)


 
class ReauthRequiredError(Exception):
    """No usable token and no way to refresh — the user must re-run Phase 1.
    API layers should catch this and send the user back through /mcpconnect."""
 
 
def _lock_key(user_id: str, server_url: str) -> str:
    digest = hashlib.sha256(server_url.encode("utf-8")).hexdigest()
    return f"marketplace:mcp:oauth:lock:{user_id}:{digest}"
 
 
async def load_token_record(redis_client, user_id: str, server_url: str) -> Optional[OAuthTokenRecord]:
    """Load + decrypt the stored token record, or None if the user has no connection."""
    ciphertext = await redis_client.get(token_store_key(user_id, server_url))
    if not ciphertext:
        return None
    fernet = _get_fernet()
    try:
        plaintext = fernet.decrypt(
            ciphertext.encode("ascii") if isinstance(ciphertext, str) else ciphertext
        )
    except Exception as exc:  
        raise Exception("Stored token could not be decrypted.")
    return OAuthTokenRecord.model_validate_json(plaintext)
 
 
def token_is_fresh(record: OAuthTokenRecord, skew: int = REFRESH_SKEW_SECONDS) -> bool:
    """True if the access token is safe to use now. If the server gave no
    expiry we can't tell — treat as fresh and rely on the reactive 401 path."""
    if record.expires_at is None:
        return True
    return int(time.time()) + skew < record.expires_at


def refresh_expiry_from(token_resp: Dict[str, Any], now: int) -> Optional[int]:
    """Keycloak's refresh_expires_in of 0 means the refresh token never expires."""
    raw = token_resp.get("refresh_expires_in")
    if raw is None or int(raw) <= 0:
        return None
    return now + int(raw)


def refresh_token_is_usable(record: OAuthTokenRecord, skew: int = REFRESH_EXPIRY_SKEW_SECONDS) -> bool:
    """True if the refresh token itself hasn't expired. Read-only check — never refreshes."""
    if not record.refresh_token:
        return False
    if record.refresh_expires_at is None:
        return True
    return int(time.time()) + skew < record.refresh_expires_at
 
 
async def refresh_access_token(
    redis_client, http_client: httpx.AsyncClient, record: OAuthTokenRecord
) -> OAuthTokenRecord:
    """Exchange the refresh token for a new access token (rotation-aware)."""
    if not record.refresh_token:
        raise ReauthRequiredError("No refresh token available; re-authentication required.")
 
    client_secret, auth_method = await get_client_secret_for_issuer(redis_client, record.issuer)
 
    data: Dict[str, Any] = {
        "grant_type": "refresh_token",
        "refresh_token": record.refresh_token,
        "client_id": record.client_id,
        "resource": record.server_url,  # RFC 8707
    }
    if record.scope:
        data["scope"] = record.scope
    auth = None
    if client_secret:
        if auth_method == "client_secret_basic":
            auth = (record.client_id, client_secret)
        else:
            data["client_secret"] = client_secret
 
    try:
        resp = await http_client.post(
            record.token_endpoint, data=data, auth=auth, headers=_USER_AGENT
        )
    except httpx.HTTPError as exc:
        raise Exception(f"Refresh request failed: {exc}")
 
    if resp.status_code != 200:
        # A rejected refresh means the grant is dead — force re-auth.
        raise ReauthRequiredError(f"Refresh token was rejected (HTTP {resp.status_code}).")
 
    try:
        tok = resp.json()
    except ValueError as exc:
        raise Exception("Token endpoint returned a non-JSON refresh response.")
 
    now = int(time.time())
    expires_in = tok.get("expires_in")
    return record.model_copy(
        update={
            "access_token": tok["access_token"],
            # If the server rotated the refresh token, adopt the new one; else keep ours.
            "refresh_token": tok.get("refresh_token") or record.refresh_token,
            "token_type": tok.get("token_type", record.token_type),
            "scope": tok.get("scope") or record.scope,
            "expires_at": (now + int(expires_in)) if expires_in else None,
            # Keycloak's SSO Session Idle slides forward on every refresh, so recompute it here too.
            "refresh_expires_at": refresh_expiry_from(tok, now),
            "obtained_at": now,
        }
    )
 
 
async def _refresh_under_lock(
    redis_client, user_id: str, server_url: str, *, force: bool
) -> OAuthTokenRecord:
    """Acquire the per-(user, server) lock, then (re)check + refresh + store."""
    lock = redis_client.lock(
        _lock_key(user_id, server_url),
        timeout=_LOCK_TTL_SECONDS,
        blocking_timeout=_LOCK_BLOCKING_TIMEOUT,
    )
    acquired = await lock.acquire()
    if not acquired:
        raise Exception("Token refresh is busy; please retry.")
    try:
        record = await load_token_record(redis_client, user_id, server_url)
        if record is None:
            raise ReauthRequiredError("No connection for this user/server.")
        # Double-checked locking: another replica may have refreshed while we waited.
        if not force and token_is_fresh(record):
            return record
        async with httpx.AsyncClient(timeout=HTTP_TIMEOUT) as http_client:
            new_record = await refresh_access_token(redis_client, http_client, record)
        await store_token_record(redis_client, new_record)
        return new_record
    finally:
        try:
            await lock.release()
        except Exception:
            pass
 
 
async def ensure_valid_token(redis_client, user_id: str, server_url: str) -> OAuthTokenRecord:
    """Return a record whose access token is safe to use now (proactive refresh)."""
    record = await load_token_record(redis_client, user_id, server_url)
    if record is None:
        raise ReauthRequiredError("No connection for this user/server.")
    if token_is_fresh(record):
        return record
    return await _refresh_under_lock(redis_client, user_id, server_url, force=False)
 
 
async def force_refresh_token(redis_client, user_id: str, server_url: str) -> OAuthTokenRecord:
    """Unconditional refresh — used by the reactive 401 retry path."""
    return await _refresh_under_lock(redis_client, user_id, server_url, force=True)