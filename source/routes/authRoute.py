from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import RedirectResponse, JSONResponse
from config.config import KEYCLOAK_BASE_URL, KEYCLOAK_REALM, KEYCLOAK_CLIENT_ID, KEYCLOAK_CLIENT_SECRET, KEYCLOAK_REDIRECT_URI, FERNET_KEY, CALLBACK_URL
from services.auth.dependencies import get_current_identity
from cryptography.fernet import Fernet
import httpx

fernet = Fernet(FERNET_KEY.encode())

router = APIRouter()

@router.get("/login")
async def login():
    auth_url = (
        f"{KEYCLOAK_BASE_URL}/realms/{KEYCLOAK_REALM}/protocol/openid-connect/auth"
        f"?client_id={KEYCLOAK_CLIENT_ID}"
        f"&response_type=code"
        f"&scope=openid profile email"
        f"&redirect_uri={KEYCLOAK_REDIRECT_URI}"
    )
    return RedirectResponse(url=auth_url)

@router.get("/login/callback")
async def login_callback(code: str = None):
    if not code:
        raise HTTPException(status_code=400, detail="Missing code")

    token_url = f"{KEYCLOAK_BASE_URL}/realms/{KEYCLOAK_REALM}/protocol/openid-connect/token"
    data = {
        "grant_type": "authorization_code",
        "code": code,
        "client_id": KEYCLOAK_CLIENT_ID,
        "client_secret": KEYCLOAK_CLIENT_SECRET,
        "redirect_uri": KEYCLOAK_REDIRECT_URI,
    }

    async with httpx.AsyncClient() as client:
        resp = await client.post(token_url, data=data)
        tokens = resp.json()

    if "access_token" not in tokens:
        raise HTTPException(status_code=401, detail="Token exchange failed")

    encrypted = fernet.encrypt(tokens["access_token"].encode()).decode()

    response = RedirectResponse(url=CALLBACK_URL)
    response.set_cookie(key="access_token", value=encrypted, httponly=True, secure=True, samesite="lax", path="/")
    return response

@router.get("/logindetails")
async def login_details(identity=Depends(get_current_identity)):
    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content={
            "status_code": status.HTTP_200_OK,
            "message": "User authenticated successfully",
            "data": {
                "authenticated": True,
                "user": identity.get("user"),
                "email": identity["email"],
                "roles": identity.get("roles", []),
                "groups": identity.get("groups", [])
            }
        }
    )


