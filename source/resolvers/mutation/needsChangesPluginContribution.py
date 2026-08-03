from graphene import Mutation, Int, NonNull
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.needsChangesContributionSchema import NeedsChangesContributionOutputSchema
from services.contributeService import update_plugin_status, fetch_plugin_details
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, REVIEWER

import os
from dotenv import load_dotenv

if(os.path.exists(".env")):
    load_dotenv()


class NeedsChangesPluginContributionMutation(Mutation):
    class Arguments:
        plugin_id = NonNull(Int)

    Output = NeedsChangesContributionOutputSchema

    @require_roles_with_response(NeedsChangesContributionOutputSchema, ADMIN, REVIEWER)
    async def mutate(self, info, **kwargs):
        try:
            user = info.context.get("user") if info and info.context else {}
            updated_by = (
                user.get("username")
                or ((user.get("email") or "").split("@")[0] if isinstance(user, dict) else None)
            ) if isinstance(user, dict) else None

            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            plugin = await fetch_plugin_details(db_pool, kwargs["plugin_id"])
            if not plugin:
                return NeedsChangesContributionOutputSchema(
                    status_code=404,
                    status_message="Failed",
                    status_details="Plugin contribution not found"
                )

            updated = await update_plugin_status(
                db_pool=db_pool,
                plugin_id=kwargs["plugin_id"],
                status="needs_changes",
                updated_by=updated_by,
            )

            if not updated:
                return NeedsChangesContributionOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details="Need changes status update failed"
                )

            return NeedsChangesContributionOutputSchema(
                status_code=200,
                status_message="Success",
                status_details="Need changes status created successfully"
            )

        except Exception as e:
            print(f"Error creating plugin need changes status: {str(e)}")
            return NeedsChangesContributionOutputSchema(
                status_code=500,
                status_message="Failed",
                status_details=str(e)
            )


'''
mutation needsChangesPluginContribution {
    needsChangesPluginContribution(
        plugin_id: <plugin_id>
    ) {
        statusCode
        statusMessage
        statusDetails
    }
}
'''
