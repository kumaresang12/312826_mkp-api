from pydantic import BaseModel
from uuid import UUID
from typing import List

class InsertContributionValidationsRequest(BaseModel):
    repo_url: str
    branch: str
    industry_type: str
    contribution_id: UUID
    contribution_agent: str
    created_by: str

class ContributionValidationAgentResult(BaseModel):
    agent: str
    validation_id: int

class ContributionAgentResponseSchema(BaseModel):
    status_code: int
    status_message: str
    contribution_id: UUID
    agents: List[ContributionValidationAgentResult]