import graphene
from connector.database.postgresConnector import get_db_pool
import services.fetchDepartmentCatalogService as service
from services.auth.check_kcrole_settings import check_roles_data_none
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR, USER, REVIEWER

from schemas.graphql.fetchDepartmentCatalogSchema import (
    FetchDepartmentCatalogResponseType
)

@check_roles_data_none(FetchDepartmentCatalogResponseType, ADMIN, CONTRIBUTOR, USER, REVIEWER)
async def fetch_department_catalog_resolver(root, info, department_id: int):

    try:
        pool = await get_db_pool()

        result = await service.fetch_department_catalog(pool, department_id)

        if result is None:
            return FetchDepartmentCatalogResponseType(
                status_code=404,
                status_message="Department not found or no catalogs",
                data=None
            )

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
