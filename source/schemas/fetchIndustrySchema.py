from typing import List, Optional
from pydantic import BaseModel, Field

class IndustryInputSchema(BaseModel):
    industry_id: List[int] = Field(..., description="industry id's mapped to solution", min_length=1)

class IndustryModel(BaseModel):
    industry_id: int
    industry_name: str
    description: Optional[str]
    is_active: bool
    image: Optional[str]
    industry_category_id: int

class IndustryOutputSchema(BaseModel):
    status_code: int
    status_message: str
    data: List[IndustryModel]
