from fastapi import HTTPException, Request, status
from cryptography.fernet import Fernet
import jwt
from jwt import PyJWKClient, ExpiredSignatureError, InvalidTokenError
from config.config import (
    KEYCLOAK_BASE_URL,
    KEYCLOAK_REALM,
    KEYCLOAK_CLIENT_ID,
    FERNET_KEY,
)
import zlib

fernet = Fernet(FERNET_KEY.encode())
jwks_url = (
    f"{KEYCLOAK_BASE_URL}/realms/{KEYCLOAK_REALM}"
    f"/protocol/openid-connect/certs"
)
jwk_client = PyJWKClient(jwks_url)

async def get_current_identity(request: Request):
    access_token = None

    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        access_token = auth_header.split(" ", 1)[1]

    elif "access_token" in request.cookies:
        encrypted_token = request.cookies.get("access_token")
        
        try:
            compressed = fernet.decrypt(encrypted_token.encode())
        except Exception:
            raise HTTPException(status_code=401, detail="Token decryption failed")

        try:
            access_token = zlib.decompress(compressed).decode()
        
        except Exception:
            try:
                access_token = compressed.decode()
            except Exception:
                raise HTTPException(status_code=401, detail="Token decompression failed")

    if not access_token:
        raise HTTPException(status_code=401, detail="Missing token")

    try:
        signing_key = jwk_client.get_signing_key_from_jwt(access_token).key

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Failed to fetch signing key"
        )

    try:
        payload = jwt.decode(
            access_token,
            signing_key,
            algorithms=["RS256"],
            issuer=f"{KEYCLOAK_BASE_URL}/realms/{KEYCLOAK_REALM}",
            options={"verify_aud": False},
        )

    except ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token expired"
        )

    except InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token"
        )

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Authentication failed: {str(e)}"
        )


    realm_roles = payload.get("realm_access", {}).get("roles", [])
    resource_access = payload.get("resource_access", {})

    client_roles_map = {
        client: data.get("roles", [])
        for client, data in resource_access.items()
    }

    all_client_roles = [
        role
        for roles in client_roles_map.values()
        for role in roles
    ]

    roles = list(set(realm_roles + all_client_roles))
    groups = payload.get("groups", [])
    return {
        "user": payload.get("preferred_username"),
        "email": payload.get("email"),
        "roles": roles,
        "groups": groups,
    }

