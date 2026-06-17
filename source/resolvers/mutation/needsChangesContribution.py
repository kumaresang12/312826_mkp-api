from graphene import Mutation, Int, NonNull
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.needsChangesContributionSchema import NeedsChangesContributionOutputSchema
from services.contributeService import update_agent_status
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, REVIEWER

import os
from dotenv import load_dotenv

if(os.path.exists(".env")):
    load_dotenv()

class NeedsChangesContributionMutation(Mutation):
    class Arguments:
        agent_id = NonNull(Int)

    Output = NeedsChangesContributionOutputSchema

    @require_roles_with_response(NeedsChangesContributionOutputSchema, ADMIN, REVIEWER)
    async def mutate(self, info, **kwargs):
        try:
            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            updated = await update_agent_status(
                db_pool=db_pool,
                agent_id=kwargs["agent_id"],
                status="needs_changes"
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
                status_details=f"Need changes status created successfully"
            )

        except Exception as e:
            print(f"Error creating need changes status: {str(e)}")
            return NeedsChangesContributionOutputSchema(
                status_code=500,
                status_message="Failed",
                status_details=str(e)
            )
        

'''
mutation needsChangesContribution {
    needsChangesContribution(
        agentId: <agent_id>
    ) {
        statusCode
        statusMessage
        statusDetails
    }
}
'''