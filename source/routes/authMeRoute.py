"""Return the authenticated marketplace user.

Roles come from the marketplace-scoped JWT after cookie → Redis → (optional)
Keycloak token exchange
"""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

router = APIRouter()


@router.get("/auth/me")
async def auth_me(request: Request):
    user = getattr(request.state, "user", None)
    if not user:
        return JSONResponse(status_code=401, content={"detail": "Authentication required"})

    return {
        "username": user.get("username"),
        "email": user.get("email"),
        "user_id": user.get("user_id"),
        "roles": user.get("roles") or [],
        "groups": user.get("groups") or [],
    }
