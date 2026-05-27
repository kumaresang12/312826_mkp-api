import graphene
from connector.database.postgresConnector import get_db_pool
import services.addCatalogDataService as service

from schemas.graphql.addCatalogDataSchema import (
    AddCatalogDataInput,
    AddCatalogDataResponseType,
    CatalogDataItemResponseType
)
from services.auth.check_kcrole_settings import check_roles_data_none
from services.auth.contibution_roles import ADMIN

class AddCatalogData(graphene.Mutation):

    class Arguments:
        input = AddCatalogDataInput(required=True)

    Output = AddCatalogDataResponseType

    @check_roles_data_none(AddCatalogDataResponseType, ADMIN)
    async def mutate(self, info, input):

        try:

            if not input.catalog_data_name or input.catalog_data_name.strip() == "":
                return AddCatalogDataResponseType(
                    status_code=400,
                    status_message="Catalog data name cannot be empty",
                    data=None
                )

            pool = await get_db_pool()

            result = await service.add_catalog_data(pool, dict(input))

            if result.get("error"):
                return AddCatalogDataResponseType(
                    status_code=400,
                    status_message=result["error"],
                    data=None
                )

            return AddCatalogDataResponseType(
                status_code=200,
                status_message="Catalog data added successfully",
                data=CatalogDataItemResponseType(**result)
            )

        except Exception as e:
            return AddCatalogDataResponseType(
                status_code=500,
                status_message=f"Unexpected server error: {str(e)}",
                data=None
            )
