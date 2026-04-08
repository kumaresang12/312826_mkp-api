import graphene
from connector.database.postgresConnector import get_db_pool
import services.updateCatalogService as service
from schemas.graphql.updateCatalogSchema import (
    AssetTypeBulkInput,
    AssetTypeMutationResponseType,
    AssetTypeItemResponseType
)


class UpdateAssetTypes(graphene.Mutation):
    class Arguments:
        input = AssetTypeBulkInput(required=True)

    Output = AssetTypeMutationResponseType

    async def mutate(self, info, input):
        try:
            pool = await get_db_pool()

            result = await service.update_asset_types(
                pool,
                [dict(item) for item in input.items]
            )

            if result is None:
                return AssetTypeMutationResponseType(
                    status_code=500,
                    status_message="Failed to update asset types",
                    data=None
                )

            response_data = [
                AssetTypeItemResponseType(
                    asset_type_id=row["asset_type_id"],
                    asset_type_name=row["asset_type_name"],
                    description=row["description"],
                    is_active=row["is_active"],
                    image=row["image"],
                    reference_table_name=row["reference_table_name"],
                    label=row["label"],
                    message=row["message"]
                )
                for row in result
            ]

            return AssetTypeMutationResponseType(
                status_code=200,
                status_message="Updated successfully",
                data=response_data
            )

        except Exception as e:
            return AssetTypeMutationResponseType(
                status_code=500,
                status_message=f"Unexpected server error: {str(e)}",
                data=None
            )
