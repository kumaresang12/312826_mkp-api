from typing import List, Optional, Union

from pydantic import BaseModel, Field


class MCPConnectRequest(BaseModel):
    server_url: str 
    user_id: str
    scopes: Optional[Union[str, List[str]]] = None


class ResponseModel(BaseModel):
    status_code: int
    status_message: str
    data: Union[str, List]

class OAuthTokenRecord(BaseModel):
    user_id: str
    server_url: str
    issuer: str
    client_id: str
    token_endpoint: str
    access_token: str
    refresh_token: Optional[str] = None
    token_type: str = "Bearer"
    scope: Optional[str] = None
    expires_at: Optional[int] = None
    refresh_expires_at: Optional[int] = None  # None => refresh token never expires (e.g. Keycloak offline token)
    obtained_at: int 