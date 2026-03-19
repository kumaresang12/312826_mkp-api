from typing import List, Optional
from pydantic import BaseModel

class SolutionModel(BaseModel):
    solution_id: int
    solution_name: str
    description: Optional[str]
    is_active: bool
    image: Optional[str]
    industry_id: List[int]
    reference_table_name: str

class SolutionOutputSchema(BaseModel):
    status_code: int
    status_message: str
    data: List[SolutionModel]

