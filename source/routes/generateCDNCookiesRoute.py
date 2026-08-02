from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from config.config import CLOUDFRONT_DNS_ROOT_DOMAIN, CLOUDFRONT_COOKIE_PATHS_LIST
from services.generateCDNCookiesService import generate_cnd_cookies
from schemas.agentTableSchema import ResponseModel
from services.auth.contibution_roles import USER, CONTRIBUTOR, REVIEWER, ADMIN

ALLOWED_ROLES = {USER, CONTRIBUTOR, REVIEWER, ADMIN}

cloudFrontRouter = APIRouter()

@cloudFrontRouter.get('/getcookies')
def get_cookies(request: Request):
    """Mint CloudFront signed cookies for CDN — only after Canvas session auth.

    Middleware (`authenticate_request`) must already have resolved
    `canvas_bff_session` → Redis → access_token and set `request.state`.
    This handler does not accept a browser Bearer token.
    """
    user = getattr(request.state, "user", None)
    access_token = getattr(request.state, "access_token", None)
    # Require Redis-resolved access token -canvas bff session flow
    if not user or not access_token:
        return JSONResponse(status_code=401, content={"detail": "Unauthorized"})

    user_roles = {
        str(role).strip().lstrip("/").lower().rsplit("/", 1)[-1]
        for role in (user.get("roles", []) or [])
        if role
    }
    if not user_roles.intersection(ALLOWED_ROLES):
        return JSONResponse(
            status_code=403,
            content={
                "detail": "Forbidden: insufficient role",
                "roles": sorted(user_roles),
                "required": sorted(ALLOWED_ROLES),
            },
        )

    try:
        cookies = generate_cnd_cookies()
        domain = CLOUDFRONT_DNS_ROOT_DOMAIN 
        # response = JSONResponse({"ok": True})
        response = {"signed_cookies": cookies}

        # for name, value in cookies.items():
        #     for path in CLOUDFRONT_COOKIE_PATHS_LIST:
        #         response.set_cookie(
        #             key=name,
        #             value=value,
        #             domain=domain,
        #             path=path,
        #             httponly=True,
        #             secure=True,
        #             samesite='Lax'
        #         )
        return response
    except Exception as e:
        return ResponseModel(status_code=500, status_message="Failed", data=str(e))
