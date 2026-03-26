import graphene
from connector.database.postgresConnector import get_db_pool
import services.fetchCatalogDataService as service
from services.languageTranslationService import get_agents

from schemas.graphql.fetchCatalogDataSchema import (
    FetchCatalogDataResponseType,
    CatalogType,
    CatalogDataType
)


async def fetch_catalog_data_resolver(root, info, **kwargs):

    try:
        pool = await get_db_pool()

        result = await service.fetch_catalog_data(pool)
        translating_fields = ["catalog_name", "catalog_description"]
        translated_data = get_agents(result, kwargs.get('lang', "en-English"), translating_fields)
        for catalog_items in translated_data:
            translating_fields = ["catalog_data_name"]
            translated_catalog_data = get_agents(catalog_items["catalog_items"], kwargs.get('lang', "en-English"), translating_fields)
            catalog_items["catalog_items"] = translated_catalog_data

        if result is None:
            return FetchCatalogDataResponseType(
                status_code=500,
                status_message="Failed to fetch catalog data",
                data=None
            )

        return FetchCatalogDataResponseType(
            status_code=200,
            status_message="Catalog fetched successfully",
            data=translated_data
        )

    except Exception as e:
        return FetchCatalogDataResponseType(
            status_code=500,
            status_message=f"Unexpected server error: {str(e)}",
            data=None
        )
