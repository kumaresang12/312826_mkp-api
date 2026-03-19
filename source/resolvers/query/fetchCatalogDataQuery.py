import graphene
from connector.database.postgresConnector import get_db_pool
import services.fetchCatalogDataService as service

from schemas.graphql.fetchCatalogDataSchema import (
    FetchCatalogDataResponseType,
    CatalogType,
    CatalogDataType
)


async def fetch_catalog_data_resolver(root, info):

    try:
        pool = await get_db_pool()

        result = await service.fetch_catalog_data(pool)

        if result is None:
            return FetchCatalogDataResponseType(
                status_code=500,
                status_message="Failed to fetch catalog data",
                data=None
            )

        return FetchCatalogDataResponseType(
            status_code=200,
            status_message="Catalog fetched successfully",
            data=result
        )

    except Exception as e:
        return FetchCatalogDataResponseType(
            status_code=500,
            status_message=f"Unexpected server error: {str(e)}",
            data=None
        )
