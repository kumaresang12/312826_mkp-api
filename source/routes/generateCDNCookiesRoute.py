from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from services.auth.dependencies import get_current_identity
from config.config import CLOUDFRONT_DNS_ROOT_DOMAIN, CLOUDFRONT_COOKIE_PATHS_LIST
from services.generateCDNCookiesService import generate_cnd_cookies
from schemas.agentTableSchema import ResponseModel

cloudFrontRouter = APIRouter()

@cloudFrontRouter.get('/getcookies')
def get_cookies(identity=Depends(get_current_identity)):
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
