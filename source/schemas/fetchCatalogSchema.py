from typing import List, Optional
from pydantic import BaseModel

class IndustryInputSchema(BaseModel):
    industry_id: List[int]

class AssetSchema(BaseModel):
    assets_id: Optional[str] = None
    asset_name: str
    description: str
    price: Optional[int] = None
    image: Optional[str] = None
    agent_protocol: str
    provider: str

class IndustrySchema(BaseModel):
    industry_id: int
    industry_name: str
    asset_details: List[AssetSchema]

class SolutionSchema(BaseModel):
    solution_id: int
    solution_name: str
    industry_details: List[IndustrySchema]

class CatalogOutputSchema(BaseModel):
    status_code: int
    message: str
    data: List[SolutionSchema]
