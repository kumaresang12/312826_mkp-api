from fastapi import APIRouter, Depends, HTTPException
from schemas.fetchEcosystemPartnerSchema import EcoSystemOutputSchema
from services.fetchEcosystemPartnerService import fetchEcosystemPartnerService
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.admin_agent import ResponseModel
from typing import Union

ecosystemRouter = APIRouter()

@ecosystemRouter.get(
    "/fetchecosystempartner",
    response_model=Union[EcoSystemOutputSchema, ResponseModel],
    description="Fetchs all EcoSystem Partner Data"
)
async def fetchEcosystemPartnerRoute(db_pool = Depends(get_db_pool)):
    try:
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))
        result = await fetchEcosystemPartnerService(db_pool)
        return EcoSystemOutputSchema(
            status_code=200,
            status_message="Success",
            data=result
        )
    except Exception as e:
        print(f"ERROR while Fetching Ecosystem Partner Data: {str(e)}") 
        return ResponseModel(
            status_code=500,
            status_message="Failed",
            data=str(e)
        )