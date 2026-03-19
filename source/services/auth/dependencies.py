from fastapi import HTTPException, Request
from cryptography.fernet import Fernet
import jwt
from jwt import PyJWKClient
from config.config import (
    KEYCLOAK_BASE_URL,
    KEYCLOAK_REALM,
    KEYCLOAK_CLIENT_ID,
    FERNET_KEY,
)

fernet = Fernet(FERNET_KEY.encode())

async def get_current_identity(request: Request):
    access_token = None

    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        access_token = auth_header.split(" ", 1)[1]

    elif "access_token" in request.cookies:
        encrypted_token = request.cookies.get("access_token")
        try:
            access_token = fernet.decrypt(encrypted_token.encode()).decode()
        except Exception:
            raise HTTPException(status_code=401, detail="Invalid token cookie")

    if not access_token:
        raise HTTPException(status_code=401, detail="Missing token")

    jwks_url = (
        f"{KEYCLOAK_BASE_URL}/realms/{KEYCLOAK_REALM}"
        f"/protocol/openid-connect/certs"
    )
    jwk_client = PyJWKClient(jwks_url)
    signing_key = jwk_client.get_signing_key_from_jwt(access_token).key

    payload = jwt.decode(
        access_token,
        signing_key,
        algorithms=["RS256"],
        issuer=f"{KEYCLOAK_BASE_URL}/realms/{KEYCLOAK_REALM}",
        options={"verify_aud": False},
    )
    realm_roles = payload.get("realm_access", {}).get("roles", [])
    client_roles = (
        payload.get("resource_access", {})
        .get(KEYCLOAK_CLIENT_ID, {})
        .get("roles", [])
    )

    roles = list(set(realm_roles + client_roles))
    groups = payload.get("groups", [])
    return {
        "user": payload.get("preferred_username"),
        "email": payload.get("email"),
        "roles": roles,
        "groups": groups,
    }

