from typing import List, Union, Optional
from pydantic import BaseModel

class LlmconfigCreate(BaseModel):
    agent_orchestrator_name: str
    provider: str
    model: str
    model_description: Optional[str] = None
    endpoint: Optional[str] = None
    token: str

class LlmconfigGet(BaseModel):
    llm_id: int
    agent_orchestrator_name: str
    provider: str
    model: str
    model_description: Optional[str] = None
    version: Optional[str] = None
    endpoint: Optional[str] = None
    token: str

class ResponseModel(BaseModel):
    status_code: int
    status_message: str
    data: Union[str, List]

class LlmconfigResponseModel(BaseModel):
    status_code: int
    status_message: str
    data: List[LlmconfigGet]

