import graphene
from connector.database.postgresConnector import get_db_pool
import services.fetchLeftNavCatalogDataService as service

from schemas.graphql.fetchLeftNavCatalogDataSchema import (
    FetchLeftNavCatalogResponseType
)


async def fetch_left_nav_catalog_data_resolver(root, info):

    try:
        pool = await get_db_pool()

        result = await service.fetch_left_nav_catalog_data(pool)

        if result is None:
            return FetchLeftNavCatalogResponseType(
                status_code=500,
                status_message="Failed to fetch left navigation catalog data",
                data=None
            )

        return FetchLeftNavCatalogResponseType(
            status_code=200,
            status_message="Left navigation catalog fetched successfully",
            data=result
        )

    except Exception as e:
        return FetchLeftNavCatalogResponseType(
            status_code=500,
            status_message=f"Unexpected server error: {str(e)}",
            data=None
        )
