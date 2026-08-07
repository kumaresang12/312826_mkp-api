from __future__ import annotations

import json
import os
import time
import httpx
from urllib.parse import urlencode
from schemas.mcpClientSchema import MCPConnectRequest, ResponseModel, OAuthTokenRecord
from services.mcpClient.oauthUtils import (
    HTTP_TIMEOUT,
    STATE_KEY_PREFIX,
    STATE_TTL_SECONDS,
    generate_pkce_pair,
    generate_state,
    get_or_register_client,
    normalize_scopes,
    normalize_server_url,
    resolve_auth_metadata,
    exchange_code_for_tokens,
    get_client_secret_for_issuer,
    store_token_record,
    load_token_record,
    token_is_fresh,
    refresh_token_is_usable,
    refresh_expiry_from,
)
from connector.database.redisConnector import redis_client
from config.config import OAUTH_CALLBACK_URL

# _UI_REDIRECT_ENV = "MCP_CLIENT_OAUTH_UI_REDIRECT_URL"



async def create_authorization_url(request: MCPConnectRequest) -> ResponseModel:
    try:
        redirect_uri = OAUTH_CALLBACK_URL
        if not redirect_uri:
            raise Exception("OAUTH_CALLBACK_URL is not configured.")
        if redis_client is None:
            raise Exception("Redis is not configured")

        if not request.user_id or not request.user_id.strip():
            raise Exception("user_id is required.")

        server_url = normalize_server_url(request.server_url)
        print(f"normalized server_url: {server_url}")
        scopes_str = normalize_scopes(request.scopes)

        async with httpx.AsyncClient(timeout=HTTP_TIMEOUT) as client:
            # 2. Discover authorization server.
            issuer, metadata = await resolve_auth_metadata(client, server_url)
            print(f"resolved auth metadata for issuer: {issuer} \n metadata: {metadata}")
            # 3. Get / create the broker's client registration for this issuer.
            registration = await get_or_register_client(
                client, redis_client, issuer, metadata, redirect_uri, scopes_str
            )
            print(f"registration: {registration}")

        authorization_endpoint = metadata.get("authorization_endpoint")
        token_endpoint = metadata.get("token_endpoint")
        if not authorization_endpoint or not token_endpoint:
            raise Exception("Authorization server metadata is missing required endpoints.")

        client_id = registration["client_id"]

        # 4. PKCE + state.
        code_verifier, code_challenge = generate_pkce_pair()
        state = generate_state()

        # 5. Persist pending flow-state for (callback). Everything callback
        #    needs to exchange the code lives here or in the DCR cache.
        flow_state = {
            "user_id": request.user_id,
            "server_url": server_url,
            "issuer": issuer,
            "code_verifier": code_verifier,
            "client_id": client_id,
            "token_endpoint": token_endpoint,
            "token_endpoint_auth_method": registration.get("token_endpoint_auth_method", "none"),
            "redirect_uri": redirect_uri,
            "scopes": scopes_str,
        }
        await redis_client.set(
            f"{STATE_KEY_PREFIX}{state}",
            json.dumps(flow_state),
            ex=STATE_TTL_SECONDS,
        )

        # 6. Build the authorization URL.
        params = {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            # RFC 8707: bind the token to this specific MCP server (resource indicator).
            "resource": server_url,
        }
        if scopes_str:
            params["scope"] = scopes_str

        authorization_url = f"{authorization_endpoint}?{urlencode(params)}"

        return ResponseModel(
            status_code=200,
            status_message="Authorization URL generated.",
            data=authorization_url,
        )

    except Exception as e: 
        print(f"Unexpected error in create_authorization_url {e}")
        return ResponseModel(
            status_code=500,
            status_message=f"Unexpected error in create_authorization_url",
            data="",
        )


# def _ui_redirect(status: str, **params) -> str:
#     """Build a redirect URL back to the configured (trusted) UI page.
#     Reason codes are fixed strings — we never reflect the OAuth server's raw
#     error_description, to avoid open-redirect / injection via the callback."""
#     base = os.getenv(_UI_REDIRECT_ENV, "").strip()
#     query = {"status": status, **{k: v for k, v in params.items() if v is not None}}
#     if not base:
#         return f"/?{urlencode(query)}"
#     sep = "&" if "?" in base else "?"
#     return f"{base}{sep}{urlencode(query)}"
 
 
async def handle_oauth_callback(*, code, state, error, error_description) -> str:
    try:
        if error:
            print(f"OAuth callback returned error={error}")
            # return _ui_redirect("error", reason="authorization_denied")
            return ResponseModel(
                status_code=500,
                status_message=f"OAuth callback returned error",
                data="",
            )
        if not state or not code:
            print(f"Missing required parameters: state and code are required.")
            # return _ui_redirect("error", reason="missing_parameters")
            return ResponseModel(
                status_code=500,
                status_message="Missing required parameters: state and code are required.",
                data="",
            )
        if redis_client is None:
            raise Exception("Redis is not configured (REDIS_URL is unset).")
 
        raw = await redis_client.getdel(f"{STATE_KEY_PREFIX}{state}")
        if not raw:
            # return _ui_redirect("error", reason="invalid_or_expired_state")
            print(f"Invalid or expired state parameter")
            return ResponseModel(
                status_code=500,
                status_message="Invalid or expired state parameter.",
                data="",
            )
        flow = json.loads(raw)
 
        # Client secret (if confidential) comes from the DCR cache, keyed by issuer.
        client_secret, dcr_auth_method = await get_client_secret_for_issuer(
            redis_client, flow["issuer"]
        )
        auth_method = flow.get("token_endpoint_auth_method") or dcr_auth_method
 
        async with httpx.AsyncClient(timeout=HTTP_TIMEOUT) as client:
            token_resp = await exchange_code_for_tokens(
                client,
                token_endpoint=flow["token_endpoint"],
                code=code,
                code_verifier=flow["code_verifier"],
                client_id=flow["client_id"],
                client_secret=client_secret,
                auth_method=auth_method,
                redirect_uri=flow["redirect_uri"],
                resource=flow["server_url"],
            )
        
        print(f"Token response received: {token_resp}")
 
        now = int(time.time())
        expires_in = token_resp.get("expires_in")
        record = OAuthTokenRecord(
            user_id=flow["user_id"],
            server_url=flow["server_url"],
            issuer=flow["issuer"],
            client_id=flow["client_id"],
            token_endpoint=flow["token_endpoint"],
            access_token=token_resp["access_token"],
            refresh_token=token_resp.get("refresh_token"),
            token_type=token_resp.get("token_type", "Bearer"),
            scope=token_resp.get("scope") or flow.get("scopes") or None,
            expires_at=(now + int(expires_in)) if expires_in else None,
            refresh_expires_at=refresh_expiry_from(token_resp, now),
            obtained_at=now,
        )
        await store_token_record(redis_client, record)
 
        # return _ui_redirect("success", server_url=flow["server_url"])
        return ResponseModel(
            status_code=200,
            status_message="OAuth callback handled successfully.",
            data="",
        )
 
    except KeyError as exc:
        print(f"Token response missing expected field: {exc}")
        # return _ui_redirect("error", reason="invalid_token_response")
        return ResponseModel(
            status_code=500,
            status_message="Token response missing expected field.",
            data="",
        )
    except Exception as e:  
        print(f"Unexpected error in handle_oauth_callback: {e}")
        # return _ui_redirect("error", reason="unexpected_error")
        return ResponseModel(
            status_code=500,
            status_message=f"Unexpected error: {e}",
            data="",
        )


async def get_connection_status(user_id: str, server_url: str) -> ResponseModel:
    try:
        if redis_client is None:
            raise Exception("Redis is not configured (REDIS_URL is unset).")
        if not user_id or not user_id.strip():
            raise Exception("user_id is required.")

        normalized = normalize_server_url(server_url)  # same normalization used for token keys
        try:
            record = await load_token_record(redis_client, user_id, normalized)
        except Exception as exc:
            # Stored token is undecryptable (e.g. rotated FERNET_KEY) — tell the UI to reconnect, not a 500.
            print(f"Could not decrypt stored token in get_connection_status: {exc}")
            return ResponseModel(status_code=409, status_message="Token expired; reconnection required.", data="expired")

        if record is None:
            return ResponseModel(status_code=404, status_message="No connection found.", data="not_connected")
        # Purely observational: never refresh or mutate the stored record here.
        if token_is_fresh(record) or refresh_token_is_usable(record):
            return ResponseModel(status_code=200, status_message="Connected.", data="connected")
        return ResponseModel(status_code=409, status_message="Token expired; reconnection required.", data="expired")

    except Exception as exc:  # noqa: BLE001
        print(f"Unexpected error in get_connection_status: {exc}")
        return ResponseModel(status_code=500, status_message=f"Unexpected error: {exc}", data="")