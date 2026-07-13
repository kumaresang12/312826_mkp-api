import os
import jwt
from jwt import PyJWKClient
from graphql import GraphQLError
from services.auth.keycloak_config import get_keycloak_openid_config
import requests
from cryptography.fernet import Fernet


def decrypt_token_if_needed(token: str) -> str:
    """
    Decrypts token if it is an encrypted cookie token.
    Otherwise returns token as-is (JWT).
    """
    if token.startswith("gAAAA"):
        key = os.getenv("FERNET_KEY")
        if not key:
            raise GraphQLError("Server misconfiguration: FERNET_KEY missing")
        try:
            fernet = Fernet(key.encode())
            decrypted = fernet.decrypt(token.encode()).decode()
            return decrypted
        except Exception as e:
            raise GraphQLError("Invalid or expired token")
    return token


def extract_user_from_token(token: str):
    config = get_keycloak_openid_config()

    try:
        token = decrypt_token_if_needed(token)

        jwk_client = PyJWKClient(config["jwks_uri"])
        signing_key = jwk_client.get_signing_key_from_jwt(token)

        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            issuer=config["issuer"],
            options={"verify_aud": False},
        )

        return {
            "username": payload.get("preferred_username"),
            "email": payload.get("email"),
            "roles": payload.get("realm_access", {}).get("roles", []),
            "groups": [g.lstrip("/") for g in payload.get("groups", [])],
        }

    except jwt.PyJWTError:
        resp = requests.post(
            config["introspection_endpoint"],
            data={"token": token},
            auth=(
                os.getenv("KEYCLOAK_CLIENT_ID"),
                os.getenv("KEYCLOAK_CLIENT_SECRET"),
            ),
        )

        if resp.status_code != 200 or not resp.json().get("active"):
            raise GraphQLError("Invalid or expired token")

        data = resp.json()

        return {
            "username": data.get("preferred_username") or data.get("username"),
            "email": data.get("email"),
            "roles": data.get("realm_access", {}).get("roles", []),
            "groups": [g.lstrip("/") for g in data.get("groups", [])],
        }

    except Exception as e:
        raise GraphQLError("Invalid or expired token")

