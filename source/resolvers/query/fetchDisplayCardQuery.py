import graphene
from connector.database.postgresConnector import get_db_pool
import services.fetchDisplayCardService as service
from services.languageTranslationService import get_agents

from schemas.graphql.fetchDisplayCardSchema import (
    FetchDisplayCardResponseType
)
from services.auth.check_kcrole_settings import check_roles_data_list
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR, USER, REVIEWER

@check_roles_data_list(FetchDisplayCardResponseType, ADMIN, CONTRIBUTOR, USER, REVIEWER)
async def fetch_display_card_resolver(root, info, **kwargs):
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
        
        translating_fields = ["card_name", "description"]
        translated_data = await get_agents( result, kwargs.get("lang", "en-English"), translating_fields)

        return FetchDisplayCardResponseType(
            status_code=200,
            status_message="Display card items fetched successfully",
            data=translated_data
        )

    except Exception as e:
        # Catching any unexpected errors at resolver level
        return FetchDisplayCardResponseType(
            status_code=500,
            status_message=f"Unexpected server error: {str(e)}",
            data=None
        )
