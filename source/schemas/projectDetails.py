from pydantic import BaseModel
from typing import Optional, List, Union
from datetime import datetime


class ProjectDetailsCreate(BaseModel):
    project_name: str
    project_description: Optional[str] = None
    project_owner: Optional[str] = None
    created_on: Optional[datetime] = None
    updated_on: Optional[datetime] = None
    created_by: Optional[str] = None
    updated_by: Optional[str] = None
    is_active: Optional[bool] = True
    budget_allocated: Optional[int] = None


class ProjectDetailsGet(BaseModel):
    project_id: int
    project_name: str
    project_description: Optional[str] = None
    project_owner: Optional[str] = None
    created_on: Optional[datetime] = None
    updated_on: Optional[datetime] = None
    created_by: Optional[str] = None
    updated_by: Optional[str] = None
    is_active: bool
    budget_allocated: Optional[int] = None


class ResponseModel(BaseModel):
    status_code: int
    status_message: str
    data: Union[str, List]


class ProjectDetailsResponseModel(BaseModel):
    status_code: int
    status_message: str
    data: List[ProjectDetailsGet]
