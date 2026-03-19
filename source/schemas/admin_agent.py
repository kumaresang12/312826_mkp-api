from pydantic import BaseModel
from typing import Optional, List, Union

class AdminAgentCreate(BaseModel):
    admin_agent_name: str
    admin_agent_url: Optional[str] = None
    description: Optional[str] = None
    is_active: Optional[bool] = True

class AdminAgentGet(BaseModel):
    admin_agent_id: int
    admin_agent_name: str
    admin_agent_url: Optional[str] = None
    description: Optional[str] = None
    is_active: bool

class ResponseModel(BaseModel):
    status_code: int
    status_message: str
    data: Union[str, List]

class AdminAgentResponseModel(BaseModel):
    status_code: int
    status_message: str
    data: List[AdminAgentGet]

class AdminAgentUpdate(BaseModel):
    is_active: bool
