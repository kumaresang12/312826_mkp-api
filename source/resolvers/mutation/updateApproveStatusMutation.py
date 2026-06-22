from graphene import Mutation, String, Int, NonNull
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.updateApproveStatusSchema import UpdateApproveStatusOutputSchema
from services.contributeService import update_approve_status
from services.auth.agent_contribution_authorization import check_roles_with_response
from services.auth.contibution_roles import REVIEWER, ADMIN

import os
from dotenv import load_dotenv

if(os.path.exists(".env")):
    load_dotenv()


class UpdateApproveStatusMutation(Mutation):
    class Arguments:
        agent_id = NonNull(Int)
        branch = NonNull(String)

    Output = UpdateApproveStatusOutputSchema

    @check_roles_with_response(UpdateApproveStatusOutputSchema, ADMIN, REVIEWER, unauthorized_kwargs={"status_details":"User not authorized to perform the action", "contribution_id":None})
    async def mutate(self, info, **kwargs):
        try:
            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            updated, contribution_id = await update_approve_status(
                db_pool=db_pool,
                agent_id=kwargs["agent_id"],
                branch=kwargs["branch"]
            )

            if not updated:
                return UpdateApproveStatusOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details="Approve status update failed",
                    contribution_id=None
                )

            return UpdateApproveStatusOutputSchema(
                status_code=200,
                status_message="Success",
                status_details="Approve status updated successfully",
                contribution_id=contribution_id
            )

        except Exception as e:
            print(f"Error updating approve status: {str(e)}")
            return UpdateApproveStatusOutputSchema(
                status_code=500,
                status_message="Failed",
                status_details=str(e),
                contribution_id=None
            )


'''
mutation updateApproveStatus {
    updateApproveStatus(
        agentId: <agent_id>
        branch: "<branch>"
    ) {
        statusCode
        statusMessage
        statusDetails
        contributionId
    }
}
'''
