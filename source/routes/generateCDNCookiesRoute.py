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
    user = getattr(request.state, "user", None)
    if not user:
        return JSONResponse(status_code=401, content={"detail": "Unauthorized"})

    user_roles = set(user.get("roles", []))
    if not user_roles.intersection(ALLOWED_ROLES):
        return JSONResponse(status_code=403, content={"detail": "Forbidden: insufficient role"})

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
