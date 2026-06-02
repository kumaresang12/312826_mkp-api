import graphene
from connector.database.postgresConnector import get_db_pool
import services.updateDepartmentCatalogService as service

from schemas.graphql.updateDepartmentCatalogSchema import (
    UpdateDepartmentCatalogInput,
    UpdateDepartmentCatalogResponseType
)
from services.auth.check_kcrole_settings import check_roles_status
from services.auth.contibution_roles import ADMIN

class UpdateDepartmentCatalog(graphene.Mutation):

    class Arguments:
        input = UpdateDepartmentCatalogInput(required=True)

    Output = UpdateDepartmentCatalogResponseType

    @check_roles_status(UpdateDepartmentCatalogResponseType, ADMIN)
    async def mutate(self, info, input):

        try:
            pool = await get_db_pool()

            result = await service.update_department_catalog(pool, input)

            if not result:
                return UpdateDepartmentCatalogResponseType(
                    status_code=500,
                    status_message="Failed to update department catalogs"
                )

            return UpdateDepartmentCatalogResponseType(
                status_code=200,
                status_message="Department catalogs updated successfully"
            )

        except Exception as e:
            return UpdateDepartmentCatalogResponseType(
                status_code=500,
                status_message=f"Unexpected server error: {str(e)}"
            )
