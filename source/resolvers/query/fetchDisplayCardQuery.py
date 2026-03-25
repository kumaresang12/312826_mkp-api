import graphene
from connector.database.postgresConnector import get_db_pool
import services.fetchDisplayCardService as service

from schemas.graphql.fetchDisplayCardSchema import (
    FetchDisplayCardResponseType
)


async def fetch_display_card_resolver(root, info):
    """
    Resolver to fetch all display card items
    """

    try:
        pool = await get_db_pool()

        result = await service.fetch_display_cards(pool)

        if result is None:
            return FetchDisplayCardResponseType(
                status_code=500,
                status_message="Failed to fetch display card items",
                data=None
            )

        return FetchDisplayCardResponseType(
            status_code=200,
            status_message="Display card items fetched successfully",
            data=result
        )

    except Exception as e:
        # Catching any unexpected errors at resolver level
        return FetchDisplayCardResponseType(
            status_code=500,
            status_message=f"Unexpected server error: {str(e)}",
            data=None
        )
