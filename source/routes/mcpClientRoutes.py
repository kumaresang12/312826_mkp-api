from fastapi import APIRouter
from fastapi import Query
from typing import Optional
from fastapi.responses import RedirectResponse, HTMLResponse

from schemas.mcpClientSchema import MCPConnectRequest, ResponseModel
from services.mcpClient.mcpClientService import create_authorization_url, handle_oauth_callback, get_connection_status

_CALLBACK_HTML = """<!doctype html>
<html><head><meta charset="utf-8"><title>Done</title></head>
<body style="font-family:sans-serif;text-align:center;margin-top:15vh">
<p>You can close this window.</p>
<button onclick="window.close()">Close</button>
<script>setTimeout(function(){window.close();}, 300);</script>
</body></html>"""

_CALLBACK_HEADERS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'",
    "Cache-Control": "no-store",
}


router = APIRouter()


@router.post("/mcpconnect", response_model=ResponseModel)
async def mcpconnect(payload: MCPConnectRequest) -> ResponseModel:
    """Return the OAuth authorization URL for the UI to load."""
    return await create_authorization_url(payload)


@router.get("/mcpclient/callback/")
async def mcpclient_callback(
    code: Optional[str] = Query(default=None),
    state: Optional[str] = Query(default=None),
    error: Optional[str] = Query(default=None),
    error_description: Optional[str] = Query(default=None),
):
    """Authorization server redirects the user's browser here. Exchanges the
    code for tokens"""
    target = await handle_oauth_callback(
        code=code, state=state, error=error, error_description=error_description
    )
    # return RedirectResponse(url=target, status_code=302)
    # return target
    return HTMLResponse(content=_CALLBACK_HTML, headers=_CALLBACK_HEADERS)


@router.get("/connection/status", response_model=ResponseModel)
async def connection_status(user_id: str, server_url: str):
    # GET query params so the UI can poll: /connection/status?user_id=...&server_url=...
    return await get_connection_status(user_id=user_id, server_url=server_url)