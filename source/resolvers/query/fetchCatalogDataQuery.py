import graphene
from connector.database.postgresConnector import get_db_pool
import services.fetchCatalogDataService as service
from services.languageTranslationService import get_agents
from services.auth.check_kcrole_settings import check_roles_data_list
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR, USER, REVIEWER

from schemas.graphql.fetchCatalogDataSchema import (
    FetchCatalogDataResponseType,
    CatalogType,
    CatalogDataType
)

@check_roles_data_list(FetchCatalogDataResponseType, ADMIN, CONTRIBUTOR, USER, REVIEWER)
async def fetch_catalog_data_resolver(root, info, **kwargs):

    try:
        pool = await get_db_pool()

        result = await service.fetch_catalog_data(pool, info)
        if result is None:
            return FetchCatalogDataResponseType(
                status_code=500,
                status_message="Failed to fetch catalog data",
                data=None
            )

        catalogs = result.get("catalogs", [])
        total_agents = result.get("total_agents", 0)
        total_mcps = result.get("total_mcps", 0)
        total_skills = result.get("total_skills", 0)
        grand_total = result.get("grand_total", 0)

        lang = kwargs.get("lang", "en-English")
        translating_fields = ["catalog_name", "catalog_description"]
        translated_data = await get_agents(catalogs, lang, translating_fields)

        for catalog_items in translated_data:
            translating_fields = ["catalog_data_name"]
            translated_catalog_data = await get_agents(catalog_items.get("catalog_items", []), lang, translating_fields)
            catalog_items["catalog_items"] = translated_catalog_data

        return FetchCatalogDataResponseType(
            status_code=200,
            status_message="Catalog fetched successfully",
            data=translated_data,
            total_agents=total_agents,
            total_mcps=total_mcps,
            total_skills=total_skills,
            grand_total=grand_total
        )

    except Exception as e:
        return FetchCatalogDataResponseType(
            status_code=500,
            status_message=f"Unexpected server error: {str(e)}",
            data=None
        )
