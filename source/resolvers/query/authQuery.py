# resolvers/query/authQuery.py
from config.config import (
    KEYCLOAK_BASE_URL,
    KEYCLOAK_REALM,
    KEYCLOAK_CLIENT_ID,
    KEYCLOAK_REDIRECT_URI,
)
from services.auth.graphql_auth import graphql_require_auth

def resolve_loginUrl(root, info):
    return (
        f"{KEYCLOAK_BASE_URL}/realms/{KEYCLOAK_REALM}/protocol/openid-connect/auth"
        f"?client_id={KEYCLOAK_CLIENT_ID}"
        f"&response_type=code"
        f"&scope=openid profile email"
        f"&redirect_uri={KEYCLOAK_REDIRECT_URI}"
    )

async def resolve_loginDetails(root, info):
    user = graphql_require_auth(info)
    return {
        "user": user["username"],
        "email": user["email"],
        "roles": user.get("roles", []),
        "groups": user.get("groups", [])
    }

