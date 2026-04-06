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
from services.logging.logger import logger

fernet = Fernet(FERNET_KEY.encode())
jwks_url = (
    f"{KEYCLOAK_BASE_URL}/realms/{KEYCLOAK_REALM}"
    f"/protocol/openid-connect/certs"
)
logger.info(f"JWKS URL initialized: {jwks_url}")
jwk_client = PyJWKClient(jwks_url)

async def get_current_identity(request: Request):
    logger.info("---- AUTH VALIDATION START ----")
    logger.info(f"Cookies received: {request.cookies}")
    access_token = None

    auth_header = request.headers.get("Authorization")
    if auth_header:
        logger.info("Authorization header present")
    if auth_header and auth_header.startswith("Bearer "):
        logger.info("Token found in Authorization header")
        access_token = auth_header.split(" ", 1)[1]

    elif "access_token" in request.cookies:
        logger.info("Token found in cookies")
        encrypted_token = request.cookies.get("access_token")
        
        try:
            compressed = fernet.decrypt(encrypted_token.encode())
            logger.info("Token decrypted successfully")
            #print("compressed token: ", compressed)
        except Exception:
            raise HTTPException(status_code=401, detail="Token decryption failed")

        try:
            access_token = zlib.decompress(compressed).decode()
            logger.info("Token decompressed successfully")
            logger.info(f"Access token: {access_token}")
        
        except Exception:
            try:
                access_token = compressed.decode()
                logger.info("Token was not compressed, used raw decode")
            except Exception:
                raise HTTPException(status_code=401, detail="Token decompression failed")

    if not access_token:
        logger.error("No access token found in request")
        raise HTTPException(status_code=401, detail="Missing token")

    try:
        signing_key = jwk_client.get_signing_key_from_jwt(access_token).key
        logger.info("Signing key retrieved successfully")

    except Exception as e:
        logger.error(f"Failed to get signing key: {str(e)}")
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
        logger.info("JWT decoded successfully")

    except ExpiredSignatureError:
        logger.info("Token expired")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token expired"
        )

    except InvalidTokenError:
        logger.info("Invalid token")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token"
        )

    except Exception as e:
        logger.info("Authentication failed")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Authentication failed: {str(e)}"
        )


    realm_roles = payload.get("realm_access", {}).get("roles", [])
    client_roles = (
        payload.get("resource_access", {})
        .get(KEYCLOAK_CLIENT_ID, {})
        .get("roles", [])
    )

    roles = list(set(realm_roles + client_roles))
    groups = payload.get("groups", [])
    logger.info(f"User: {payload.get('preferred_username')}")
    logger.info(f"Email: {payload.get('email')}")
    logger.info(f"Realm roles count: {len(realm_roles)}")
    logger.info(f"Client roles count: {len(client_roles)}")
    logger.info(f"Total roles count: {len(roles)}")
    logger.info(f"Groups count: {len(groups)}")

    logger.info("---- AUTH VALIDATION SUCCESS ----")
    return {
        "user": payload.get("preferred_username"),
        "email": payload.get("email"),
        "roles": roles,
        "groups": groups,
    }

