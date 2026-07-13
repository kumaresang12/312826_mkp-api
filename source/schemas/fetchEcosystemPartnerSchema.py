from typing import List, Optional
from pydantic import BaseModel

class EcosystemPartnerModel(BaseModel):
    ecosystem_partner_id: int
    ecosystem_partner_name: str
    description: Optional[str]
    is_active: bool
    image: Optional[str]

class EcoSystemOutputSchema(BaseModel):
    status_code: int
    status_message: str
    data: List[EcosystemPartnerModel]
