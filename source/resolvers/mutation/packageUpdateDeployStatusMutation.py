from graphene import Mutation, Int, NonNull
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.packageUpdateDeployStatusSchema import PackageUpdateDeployStatusOutputSchema
from services.packageUpdateDeployStatusService import package_update_deploy_status
from services.auth.agent_contribution_authorization import check_roles_with_response
from services.auth.contibution_roles import REVIEWER, ADMIN

import os
from dotenv import load_dotenv

if os.path.exists(".env"):
    load_dotenv()


class PackageUpdateDeployStatusMutation(Mutation):
    class Arguments:
        agent_id = NonNull(Int)

    Output = PackageUpdateDeployStatusOutputSchema
    @check_roles_with_response(PackageUpdateDeployStatusOutputSchema, ADMIN, REVIEWER, unauthorized_kwargs={
        "status_details":"User not authorized to perform the action", 
        "contribution_id":None,
        "agent_id":None,
        "deployed":None,
        "updated_at":None
    })
    async def mutate(self, info, **kwargs):
        try:
            db_pool = await get_db_pool()

            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            success, data = await package_update_deploy_status(
                db_pool=db_pool,
                agent_id=kwargs["agent_id"]
            )

            if not success:
                return PackageUpdateDeployStatusOutputSchema(
                    status_code=404,
                    status_message="Failed",
                    status_details="Agent not found or deploy update failed",
                    contribution_id=None,
                    agent_id=None,
                    deployed=None,
                    updated_at=None
                )

            return PackageUpdateDeployStatusOutputSchema(
                status_code=200,
                status_message="Success",
                status_details="Agent deployed successfully",
                contribution_id=data["contribution_id"],
                agent_id=data["agent_id"],
                deployed=data["deployed"],
                updated_at=data["updated_at"]
            )

        except Exception as e:
            print(f"Error updating deploy status: {str(e)}")
            return PackageUpdateDeployStatusOutputSchema(
                status_code=500,
                status_message="Failed",
                status_details=str(e),
                contribution_id=None,
                agent_id=None,
                deployed=None,
                updated_at=None
            )
