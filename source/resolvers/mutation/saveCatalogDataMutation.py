import graphene
from connector.database.postgresConnector import get_db_pool
import services.saveCatalogDataService as service

from schemas.graphql.saveCatalogDataSchema import (
    SaveCatalogDataInput,
    SaveCatalogDataResponseType
)


class SaveCatalogData(graphene.Mutation):

    class Arguments:
        input = SaveCatalogDataInput(required=True)

    Output = SaveCatalogDataResponseType

    async def mutate(self, info, input):

        try:
            pool = await get_db_pool()

            result = await service.save_catalog_data(pool, input)

            if not result:
                return SaveCatalogDataResponseType(
                    status_code=500,
                    status_message="Failed to save catalog data"
                )

            return SaveCatalogDataResponseType(
                status_code=200,
                status_message="Catalog data saved successfully"
            )

        except Exception as e:
            return SaveCatalogDataResponseType(
                status_code=500,
                status_message=f"Unexpected server error: {str(e)}"
            )
