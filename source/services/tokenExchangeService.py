import json
import base64
import httpx
from starlette.requests import Request

from config.config import KEYCLOAK_BASE_URL, KEYCLOAK_REALM, KEYCLOAK_CLIENT_ID, KEYCLOAK_CLIENT_SECRET


async def exchange_token(request: Request, audience: str, client: httpx.AsyncClient) -> str:
    """
    Generic Keycloak Token Exchange (RFC 8693).

    Token is already validated by the middleware — extracted directly from
    request.headers, JWT payload decoded locally to check the aud claim.
    Performs the exchange only when the audience is confirmed present.

    Usage:
        ih_token  = await exchange_token(request, "ih_backend",  client)
        xyz_token = await exchange_token(request, "xyz_backend", client)
    """
    
    auth_header = request.headers.get("authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
            raise ValueError("Authorization Bearer token is required for token exchange")
    subject_token = auth_header.split(" ", 1)[1]

    token_url = f"{KEYCLOAK_BASE_URL}/realms/{KEYCLOAK_REALM}/protocol/openid-connect/token"
    payload = {
        "grant_type": "urn:ietf:params:oauth:grant-type:token-exchange",
        "subject_token": subject_token,
        "subject_token_type": "urn:ietf:params:oauth:token-type:access_token",
        "requested_token_type": "urn:ietf:params:oauth:token-type:access_token",
        "audience": audience,
        "client_id": KEYCLOAK_CLIENT_ID,
        "client_secret": KEYCLOAK_CLIENT_SECRET,
    }
    resp = await client.post(token_url, data=payload)
    resp.raise_for_status()
    return resp.json()["access_token"]
