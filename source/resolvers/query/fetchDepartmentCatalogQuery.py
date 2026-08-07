import graphene
from connector.database.postgresConnector import get_db_pool
import services.fetchDepartmentCatalogService as service
from services.auth.check_kcrole_settings import check_roles_data_none
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR, USER, REVIEWER
from services.languageTranslationService import get_agents

from schemas.graphql.fetchDepartmentCatalogSchema import (
    FetchDepartmentCatalogResponseType
)

@check_roles_data_none(FetchDepartmentCatalogResponseType, ADMIN, CONTRIBUTOR, USER, REVIEWER)
async def fetch_department_catalog_resolver(root, info, department_id: int,**kwargs):

    try:
        pool = await get_db_pool()

        result = await service.fetch_department_catalog(pool, department_id)

        if result is None:
            return FetchDepartmentCatalogResponseType(
                status_code=404,
                status_message="Department not found or no catalogs",
                data=None
            )
            
        lang = kwargs.get("lang", "en-English")

        if not lang.startswith("en"):

            catalog_fields = ["catalog_name", "catalog_description"]

            translated_catalogs = await get_agents(result.get("catalogs", []),lang,catalog_fields)

            for catalog in translated_catalogs:
                items = catalog.get("catalog_items", [])
                if items:
                    item_fields = ["catalog_data_name"]
                    translated_items = await get_agents(items,lang,item_fields) or items
                    catalog["catalog_items"] = translated_items
            result["catalogs"] = translated_catalogs

        return FetchDepartmentCatalogResponseType(
            status_code=200,
            status_message="Department catalogs fetched successfully",
            data=result
        )

    except Exception as e:
        return FetchDepartmentCatalogResponseType(
            status_code=500,
            status_message=f"Unexpected server error: {str(e)}",
            data=None
        )
