from fastapi import APIRouter, Depends, HTTPException
from schemas.fetchSolutionSchema import SolutionOutputSchema
from services.fetchSolutionService import fetchSolutionService
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.admin_agent import ResponseModel
from typing import Union

solutionRouter = APIRouter()

@solutionRouter.get(
    "/fetchsolution",
    response_model=Union[SolutionOutputSchema, ResponseModel],
    description="Fetchs all Solution Data"
)
async def fetchSolutionRoute(db_pool = Depends(get_db_pool)):
    try:
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))
        result = await fetchSolutionService(db_pool)
        return SolutionOutputSchema(
            status_code=200,
            status_message="Success",
            data=result
        )
    except Exception as e:
        print(f"ERROR while Fetching Solution Data: {str(e)}") 
        return ResponseModel(
            status_code=500,
            status_message="Failed",
            data=str(e)
        )