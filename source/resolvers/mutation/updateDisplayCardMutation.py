import graphene
from connector.database.postgresConnector import get_db_pool
import services.updateDisplayCardService as service

from schemas.graphql.updateDisplayCardSchema import (
    UpdateDisplayCardItemsInput,
    UpdateDisplayCardItemsResponseType
)
from services.auth.check_kcrole_settings import check_roles_status
from services.auth.contibution_roles import ADMIN

class UpdateDisplayCardItems(graphene.Mutation):

    class Arguments:
        input = UpdateDisplayCardItemsInput(required=True)

    Output = UpdateDisplayCardItemsResponseType

    @check_roles_status(UpdateDisplayCardItemsResponseType, ADMIN)
    async def mutate(self, info, input):
        """
        Mutation to toggle display card items active/inactive
        """

        try:
            pool = await get_db_pool()

            result = await service.update_display_card_items(pool, input)

            if not result:
                return UpdateDisplayCardItemsResponseType(
                    status_code=500,
                    status_message="Failed to update display card items"
                )

            return UpdateDisplayCardItemsResponseType(
                status_code=200,
                status_message="Display card items updated successfully"
            )

        except Exception as e:
            # Catch unexpected issues at mutation level
            return UpdateDisplayCardItemsResponseType(
                status_code=500,
                status_message=f"Unexpected server error: {str(e)}"
            )
