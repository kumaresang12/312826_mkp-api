# resolvers/query/authQuery.py
import httpx
from services.auth.graphql_auth import graphql_require_auth

def resolve_tokenGeneration(
    root,
    info,
    authorizeUrl,
    clientId,
    redirectUri,
    scope="openid profile email"
):
    print(redirectUri)
    return (
        f"{authorizeUrl}"
        f"?client_id={clientId}"
        f"&response_type=code"
        f"&scope={scope or 'openid profile email'}"
        f"&redirect_uri={redirectUri}"
)

async def resolve_tokenCallback(
    root,
    info,
    code,
    tokenUrl,
    clientId,
    clientSecret,
    redirectUri,
):
    payload = {
        "grant_type": "authorization_code",
        "code": code,
        "client_id": clientId,
        "client_secret": clientSecret,
        "redirect_uri": redirectUri,
    }

    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.post(
            tokenUrl,
            data=payload,
            headers={
                "Content-Type": "application/x-www-form-urlencoded"
            },
        )
    
    tokens = response.json()

    return {
        "accessToken": tokens.get("access_token"),
        "refreshToken": tokens.get("refresh_token"),
        "expiresIn": tokens.get("expires_in"),
        "tokenType": tokens.get("token_type"),
    }

async def resolve_loginDetails(root, info):
    user = graphql_require_auth(info)
    return {
        "user": user["username"],
        "email": user["email"],
        "roles": user.get("roles", []),
        "groups": user.get("groups", [])
    }

