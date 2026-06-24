import json
import base64
import httpx
from starlette.requests import Request

from config.config import KEYCLOAK_BASE_URL, KEYCLOAK_REALM, KEYCLOAK_CLIENT_ID, KEYCLOAK_CLIENT_SECRET

def _decode_jwt_payload(token: str) -> dict:
    """Decode JWT payload without signature verification (token already validated by middleware)."""
    try:
        payload_part = token.split(".")[1]
        padding = 4 - len(payload_part) % 4
        if padding != 4:
            payload_part += "=" * padding
        return json.loads(base64.urlsafe_b64decode(payload_part))
    except Exception:
        return {}


def _validate_audience(claims: dict, audience: str) -> None:
    """Raise PermissionError if the required audience is not present in the token claims."""
    aud_claim = claims.get("aud")
    present = (
        audience in aud_claim if isinstance(aud_claim, list)
        else aud_claim == audience
    )
    if not present:
        raise PermissionError(
            f"Unauthorized: token is not valid for this request. "
            f"Required audience '{audience}' is missing from the token. "
            f"Ensure the token is issued with the correct audience scope."
        )


async def exchange_token(request: Request, audience: str, client: httpx.AsyncClient) -> str:
    """
    Generic Keycloak Token Exchange (RFC 8693).

    Token is already validated by the middleware — extracted directly from
    request.headers, JWT payload decoded locally to check the aud claim.
    Raises PermissionError if the required audience is not present in the token.
    Performs the exchange only when the audience is confirmed present.

    Usage:
        ih_token  = await exchange_token(request, "ih_backend",  client)
        xyz_token = await exchange_token(request, "xyz_backend", client)
    """
    
    auth_header = request.headers.get("authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
            raise ValueError("Authorization Bearer token is required for token exchange")
    subject_token = auth_header.split(" ", 1)[1]

    claims = _decode_jwt_payload(subject_token)
    _validate_audience(claims, audience)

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
