import graphene
from connector.database.postgresConnector import get_db_pool
import services.readCatalogService as service
from schemas.graphql.catalogReadSchema import (
    CatalogQueryResponseType,
    CatalogItemType
)


async def get_catalog_items_resolver(root, info):
    try:
        pool = await get_db_pool()

        result = await service.fetch_catalog_items(pool)

        if result is None:
            return CatalogQueryResponseType(
                status_code=500,
                status_message="Failed to fetch catalog items",
                data=None
            )

        response_data = [
            CatalogItemType(
                asset_type_id=row["asset_type_id"],
                asset_type_name=row["asset_type_name"],
                description=row["description"],
                is_active=row["is_active"],
                image=row["image"],
                reference_table_name=row["reference_table_name"],
                label=row["label"],
            )
            for row in result
        ]

        return CatalogQueryResponseType(
            status_code=200,
            status_message="Catalog fetched successfully",
            data=response_data
        )

    except Exception as e:
        return CatalogQueryResponseType(
            status_code=500,
            status_message=f"Unexpected server error: {str(e)}",
            data=None
        )
