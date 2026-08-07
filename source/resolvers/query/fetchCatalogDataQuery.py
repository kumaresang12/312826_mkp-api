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

        federated_tenant_id = kwargs.get("federated_tenant_id")
        try:
            federated_tenant_id = int(federated_tenant_id) if federated_tenant_id is not None else None
        except (TypeError, ValueError):
            federated_tenant_id = None

        catalog_ids = kwargs.get("catalog_ids")
        if isinstance(catalog_ids, (list, tuple)):
            normalized_catalog_ids = []
            for value in catalog_ids:
                try:
                    normalized_catalog_ids.append(int(value))
                except (TypeError, ValueError):
                    continue
            catalog_ids = normalized_catalog_ids or None
        else:
            catalog_ids = None

        result = await service.fetch_catalog_data(pool, federated_tenant_id, catalog_ids)
        if result is None:
            return FetchCatalogDataResponseType(
                status_code=500,
                status_message="Failed to fetch catalog data",
                data=None
            )

        lang = kwargs.get("lang", "en-English")
        translating_fields = ["catalog_name", "catalog_description"]
        translated_data = await get_agents(result, lang, translating_fields)

        for catalog_items in translated_data:
            translating_fields = ["catalog_data_name"]
            translated_catalog_data = await get_agents(catalog_items.get("catalog_items", []), lang, translating_fields)
            catalog_items["catalog_items"] = translated_catalog_data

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
