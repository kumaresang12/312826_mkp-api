import graphene
from connector.database.postgresConnector import get_db_pool
import services.fetchLeftNavCatalogDataService as service

from schemas.graphql.fetchLeftNavCatalogDataSchema import (
    FetchLeftNavCatalogResponseType
)
from services.languageTranslationService import get_agents
from services.auth.check_kcrole_settings import check_roles_data_list
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR, USER, REVIEWER

@check_roles_data_list(FetchLeftNavCatalogResponseType, ADMIN, CONTRIBUTOR, USER, REVIEWER)
async def fetch_left_nav_catalog_data_resolver(root, info, **kwargs):

    try:
        pool = await get_db_pool()

        result = await service.fetch_left_nav_catalog_data(pool)

        if result is None:
            return FetchLeftNavCatalogResponseType(
                status_code=500,
                status_message="Failed to fetch left navigation catalog data",
                data=None
            )
        
        lang = kwargs.get("lang", "en-English")
        translating_fields = ["catalog_name", "catalog_description"]
        translated_data = await get_agents(result, lang, translating_fields)

        for catalog_items in translated_data:
            translating_fields = ["catalog_data_name"]
            translated_catalog_data = await get_agents(catalog_items.get("catalog_items", []),lang, translating_fields)
            catalog_items["catalog_items"] = translated_catalog_data

        return FetchLeftNavCatalogResponseType(
            status_code=200,
            status_message="Left navigation catalog fetched successfully",
            data=translated_data
        )

    except Exception as e:
        return FetchLeftNavCatalogResponseType(
            status_code=500,
            status_message=f"Unexpected server error: {str(e)}",
            data=None
        )
