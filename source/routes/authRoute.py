from fastapi import APIRouter, Depends, HTTPException, status, Request
from fastapi.responses import RedirectResponse, JSONResponse
from config.config import KEYCLOAK_BASE_URL, KEYCLOAK_REALM, KEYCLOAK_CLIENT_ID, KEYCLOAK_CLIENT_SECRET, KEYCLOAK_REDIRECT_URI, FERNET_KEY, CALLBACK_URL
from services.auth.dependencies import get_current_identity
from cryptography.fernet import Fernet
import httpx
import zlib

fernet = Fernet(FERNET_KEY.encode())

router = APIRouter()

@router.get("/login")
async def login(request: Request):

    auth_url = (
        f"{KEYCLOAK_BASE_URL}/realms/{KEYCLOAK_REALM}/protocol/openid-connect/auth"
        f"?client_id={KEYCLOAK_CLIENT_ID}"
        f"&response_type=code"
        f"&scope=openid profile email"
        f"&redirect_uri={KEYCLOAK_REDIRECT_URI}"
    )

    return RedirectResponse(url=auth_url)

@router.get("/login/callback")
async def login_callback(request: Request, code: str = None):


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

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(token_url, data=data)
    except Exception as e:
        raise HTTPException(status_code=500, detail="Keycloak connection failed")
        
    try:
        tokens = resp.json()
    except Exception as e:
        raise HTTPException(status_code=500, detail="Invalid token response")

    if "access_token" not in tokens:
        raise HTTPException(status_code=401, detail="Token exchange failed")

    access_token = tokens["access_token"]
    refresh_token = tokens.get("refresh_token")
    if not refresh_token:
        raise HTTPException(status_code=401, detail="Missing refresh token from Keycloak")

    compressed = zlib.compress(access_token.encode())

    encrypted_access = fernet.encrypt(compressed).decode()
    encrypted_refresh = fernet.encrypt(refresh_token.encode()).decode()

    try:
        response = RedirectResponse(url=CALLBACK_URL)
        response.set_cookie(key="access_token", value=encrypted_access, httponly=True, secure=True, samesite="lax", path="/")

    except Exception as e:
        raise HTTPException(status_code=500, detail="Cookie setting failed")

    response.set_cookie(
        key="refresh_token",
        value=encrypted_refresh,
        httponly=True,
        secure=True,
        samesite="lax",
        path="/"
    )

    return response

@router.get("/refresh")
async def refresh_token(request: Request):
    refresh_cookie = request.cookies.get("refresh_token")

    if not refresh_cookie:
        raise HTTPException(status_code=401, detail="Missing refresh token")

    try:
        refresh_token = fernet.decrypt(refresh_cookie.encode()).decode()
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    token_url = f"{KEYCLOAK_BASE_URL}/realms/{KEYCLOAK_REALM}/protocol/openid-connect/token"

    data = {
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
        "client_id": KEYCLOAK_CLIENT_ID,
        "client_secret": KEYCLOAK_CLIENT_SECRET,
    }

    async with httpx.AsyncClient() as client:
        resp = await client.post(token_url, data=data)
        tokens = resp.json()

    if "access_token" not in tokens:
        raise HTTPException(status_code=401, detail="Refresh failed")

    new_access = tokens["access_token"]
    new_refresh = tokens.get("refresh_token", refresh_token)

    compressed = zlib.compress(new_access.encode())
    encrypted_access = fernet.encrypt(compressed).decode()

    encrypted_refresh = fernet.encrypt(new_refresh.encode()).decode()

    response = JSONResponse(content={"message": "Token refreshed"})

    response.set_cookie(
        key="access_token",
        value=encrypted_access,
        httponly=True,
        secure=True,
        samesite="lax",
        path="/"
    )

    response.set_cookie(
        key="refresh_token",
        value=encrypted_refresh,
        httponly=True,
        secure=True,
        samesite="lax",
        path="/"
    )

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

@router.get("/logout")
async def logout(request: Request):

    refresh_cookie = request.cookies.get("refresh_token")

    if refresh_cookie:
        try:
            refresh_token = fernet.decrypt(refresh_cookie.encode()).decode()

            logout_url = f"{KEYCLOAK_BASE_URL}/realms/{KEYCLOAK_REALM}/protocol/openid-connect/logout"

            data = {
                "client_id": KEYCLOAK_CLIENT_ID,
                "client_secret": KEYCLOAK_CLIENT_SECRET,
                "refresh_token": refresh_token,
            }

            async with httpx.AsyncClient() as client:
                resp = await client.post(logout_url, data=data)


        except Exception as e:
            pass 

    response = RedirectResponse(url=CALLBACK_URL)  

    response.delete_cookie("access_token", path="/")
    response.delete_cookie("refresh_token", path="/")

    return response
