from fastapi import APIRouter, Depends, HTTPException
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.fetchCatalogSchema import CatalogOutputSchema
from services.fetchCatalogService import fetchCatalogService
from services.fetchSolutionService import fetchSolutionService
from schemas.admin_agent import ResponseModel
from typing import Union

catalogRouter = APIRouter()

@catalogRouter.get(
    "/fetchcatalog",
    response_model=Union[CatalogOutputSchema,ResponseModel],
    description="Fetches all catalogs based on solution"
)
async def fetchCatalogRoute(db_pool = Depends(get_db_pool)):
    try:
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))
        data = await fetchSolutionService(db_pool)
        result = await fetchCatalogService(data, db_pool)
        return CatalogOutputSchema(
            status_code=200,
            message="Success",
            data=result
        )
    except Exception as e:
        print(f"ERROR while Fetching Catalog Data: {str(e)}")
        return ResponseModel(
            status_code=500,
            message="Failed",
            data=str(e)
        )
