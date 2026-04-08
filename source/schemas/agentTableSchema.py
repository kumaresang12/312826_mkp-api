from pydantic import BaseModel, Field
from typing import Optional, List, Union
from uuid import UUID

class AgentCreate(BaseModel):
    name: str
    description: Optional[str]
    industry_type_id: Optional[int]
    is_global: Optional[bool] = True
    agent_protocol: Optional[str]
    is_dependent: Optional[bool] = False
    dependent_asset_id: Optional[str]
    repo_url: Optional[str]
    branch: Optional[str]
    is_standalone: Optional[bool] = False
    agent_endpoint: Optional[str]
    provider: Optional[str]
    validation_status: Optional[bool] = "not_started"
    is_publish: Optional[bool] = False
    is_active: Optional[bool] = True
    contribution_id: UUID
    is_a2a: Optional[bool] = True
    created_by: str = Field(..., max_length=64)


class AgentGet(BaseModel):
    agent_id: int
    name: str
    description: str
    contribution_id: UUID
    is_active: bool
    is_global: bool
    is_publish: bool

    

class ResponseModel(BaseModel):
    status_code: int
    status_message: str
    data: Union[str, List]

class AgentResponseModel(BaseModel):
    status_code: int
    status_message: str
    data: List[AgentGet]

