import graphene
from connector.database.postgresConnector import get_db_pool
import services.addCatalogService as service

from schemas.graphql.addCatalogSchema import (
    AddCatalogInput,
    AddCatalogResponseType,
    CatalogItemResponseType
)
from services.auth.check_kcrole_settings import check_roles_data_none
from services.auth.contibution_roles import ADMIN

class AddCatalog(graphene.Mutation):

    class Arguments:
        input = AddCatalogInput(required=True)

    Output = AddCatalogResponseType

    @check_roles_data_none(AddCatalogResponseType, ADMIN)
    async def mutate(self, info, input):

        try:

            #Empty string input validation 
            if not input.catalog_name or input.catalog_name.strip() == "":
                return AddCatalogResponseType(
                    status_code=400,
                    status_message="Catalog name cannot be empty",
                    data=None
                )

            pool = await get_db_pool()

            result = await service.add_catalog(pool, dict(input))

            if result.get("error"):
                return AddCatalogResponseType(
                    status_code=400,
                    status_message=result["error"],
                    data=None
                )

            return AddCatalogResponseType(
                status_code=200,
                status_message="Catalog added successfully",
                data=CatalogItemResponseType(**result)
            )

        except Exception as e:
            return AddCatalogResponseType(
                status_code=500,
                status_message=f"Unexpected server error: {str(e)}",
                data=None
            )
