from fastapi import APIRouter, Depends, HTTPException
from schemas.fetchIndustrySchema import IndustryOutputSchema, IndustryInputSchema
from services.fetchIndustryService import fetchIndustryService
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.admin_agent import ResponseModel
from typing import Union

industryRouter = APIRouter()

@industryRouter.post(
    "/fetchindustry",
    response_model=Union[IndustryOutputSchema, ResponseModel],
    description="Fetchs Industry Details based on Industry_id's"
)
async def fetchIndustryRoute(industryinput: IndustryInputSchema, db_pool = Depends(get_db_pool)):
    try:
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))
        result = await fetchIndustryService(industryinput, db_pool)
        return IndustryOutputSchema(
            status_code=200,
            status_message="Success",
            data=result
        )
    except Exception as e:
        print(f"ERROR while Fetching Industry Data: {str(e)}") 
        return ResponseModel(
            status_code=500,
            status_message="Failed",
            data=str(e)
        )