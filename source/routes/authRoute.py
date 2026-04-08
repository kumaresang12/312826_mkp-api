from fastapi import APIRouter, Depends, HTTPException, status, Request
from fastapi.responses import RedirectResponse, JSONResponse
from config.config import KEYCLOAK_BASE_URL, KEYCLOAK_REALM, KEYCLOAK_CLIENT_ID, KEYCLOAK_CLIENT_SECRET, KEYCLOAK_REDIRECT_URI, FERNET_KEY, CALLBACK_URL
from services.auth.dependencies import get_current_identity
from cryptography.fernet import Fernet
import httpx
import zlib
from services.logging.logger import logger

fernet = Fernet(FERNET_KEY.encode())

router = APIRouter()

@router.get("/login")
async def login(request: Request):
    logger.debug("---- LOGIN START ----")

    logger.debug(f"Incoming request URL: {request.url}")
    logger.debug(f"Client host: {request.client.host if request.client else 'unknown'}")
    auth_url = (
        f"{KEYCLOAK_BASE_URL}/realms/{KEYCLOAK_REALM}/protocol/openid-connect/auth"
        f"?client_id={KEYCLOAK_CLIENT_ID}"
        f"&response_type=code"
        f"&scope=openid profile email"
        f"&redirect_uri={KEYCLOAK_REDIRECT_URI}"
    )
    logger.debug(f"Generated Keycloak auth URL: {auth_url}")
    logger.debug("---- LOGIN REDIRECTING TO KEYCLOAK ----")

    return RedirectResponse(url=auth_url)

@router.get("/login/callback")
async def login_callback(request: Request, code: str = None):

    logger.debug("---- LOGIN CALLBACK START ----")

    logger.debug(f"Callback URL: {request.url}")
    logger.debug(f"Client host: {request.client.host if request.client else 'unknown'}")

    if not code:
        logger.error("Missing authorization code in callback")
        raise HTTPException(status_code=400, detail="Missing code")

    logger.debug(f"Received authorization code (partial): {code[:20]}...")
    token_url = f"{KEYCLOAK_BASE_URL}/realms/{KEYCLOAK_REALM}/protocol/openid-connect/token"
    logger.debug(f"Token endpoint: {token_url}")

    data = {
        "grant_type": "authorization_code",
        "code": code,
        "client_id": KEYCLOAK_CLIENT_ID,
        "client_secret": KEYCLOAK_CLIENT_SECRET,
        "redirect_uri": KEYCLOAK_REDIRECT_URI,
    }
    logger.debug(f"Token request payload: grant_type=authorization_code, client_id={KEYCLOAK_CLIENT_ID}")

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(token_url, data=data)
    except Exception as e:
        logger.error(f"Error calling Keycloak token API: {str(e)}")
        raise HTTPException(status_code=500, detail="Keycloak connection failed")
        
    logger.debug(f"Keycloak response status: {resp.status_code}")
    logger.debug(f"Keycloak raw response: {resp.text}")
        
    try:
        tokens = resp.json()
    except Exception as e:
        logger.error(f"Failed to parse JSON response: {str(e)}")
        raise HTTPException(status_code=500, detail="Invalid token response")

    if "access_token" not in tokens:
        logger.error("Token exchange failed: access_token not found in response")
        logger.error(f"Full token response: {tokens}")
        raise HTTPException(status_code=401, detail="Token exchange failed")

    access_token = tokens["access_token"]
    logger.debug(f"Access token length: {len(access_token)}")
    refresh_token = tokens.get("refresh_token")
    if not refresh_token:
        raise HTTPException(status_code=401, detail="Missing refresh token from Keycloak")

    compressed = zlib.compress(access_token.encode())
    logger.debug(f"Compressed size: {len(compressed)}")

    encrypted_access = fernet.encrypt(compressed).decode()
    logger.debug(f"Encrypted size: {len(encrypted_access)}")
    encrypted_refresh = fernet.encrypt(refresh_token.encode()).decode()

    try:
        response = RedirectResponse(url=CALLBACK_URL)
        response.set_cookie(key="access_token", value=encrypted_access, httponly=True, secure=True, samesite="lax", path="/")

        logger.debug("Access token cookie set successfully")

    except Exception as e:
        logger.error(f"Failed to set cookie: {str(e)}")
        raise HTTPException(status_code=500, detail="Cookie setting failed")

    logger.debug("---- LOGIN CALLBACK SUCCESS ----")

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

    logger.debug("---- LOGIN DETAILS START ----")

    logger.debug(f"User: {identity.get('user')}")
    logger.debug(f"Email: {identity.get('email')}")
    logger.debug(f"Roles count: {len(identity.get('roles', []))}")
    logger.debug(f"Groups count: {len(identity.get('groups', []))}")

    logger.debug("---- LOGIN DETAILS SUCCESS ----")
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

    logger.debug("---- LOGOUT START ----")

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

            logger.debug(f"Keycloak logout status: {resp.status_code}")

        except Exception as e:
            logger.error(f"Keycloak logout failed: {str(e)}")

    response = RedirectResponse(url=CALLBACK_URL)  

    response.delete_cookie("access_token", path="/")
    response.delete_cookie("refresh_token", path="/")

    logger.info("Cookies cleared successfully")

    return response
