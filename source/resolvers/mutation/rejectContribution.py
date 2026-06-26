from graphene import Mutation, String, Int, NonNull
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.rejectContributionSchema import RejectContributionOutputSchema
from services.contributeService import update_reject_status, get_scm_config_from_app_config
from services.mcpService import reject_repo_pr
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, REVIEWER

import os
from dotenv import load_dotenv

if(os.path.exists(".env")):
    load_dotenv()


class RejectContributionMutation(Mutation):
    class Arguments:
        agent_id = NonNull(Int)
        name = String()
        merge_ref = String()

    Output = RejectContributionOutputSchema

    @require_roles_with_response(RejectContributionOutputSchema, ADMIN, REVIEWER)
    async def mutate(self, info, **kwargs):
        try:
            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            scm = await get_scm_config_from_app_config(db_pool)

            base_url = scm["repo_url"]
            organization = scm["organization"]
            token_name = scm["token_name"]

            MCP_SERVERS = {
                "MCP_STORE": {
                    "url": f"{os.getenv('SCM_MCP_URL')}",
                    "transport": "streamable_http"
                }
            }

            scm_type = scm.get("scm_type")

            reject_details = await reject_repo_pr(
                base_url=base_url,
                repo=f"{organization}/{kwargs['name'].replace(' ', '')}",
                token=token_name.strip(),
                merge_ref=kwargs["merge_ref"],
                mcp_servers=MCP_SERVERS,
                scm_type=scm_type
            )

            if not reject_details or reject_details.get("status") == "error":
                return RejectContributionOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details=reject_details.get("message") if reject_details and reject_details.get("message") else "Rejecting Pull Request failed",
                )

            updated = await update_reject_status(
                db_pool=db_pool,
                agent_id=kwargs["agent_id"]
            )

            if not updated:
                return RejectContributionOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details="Merge Request status update failed"
                )

            return RejectContributionOutputSchema(
                status_code=200,
                status_message="Success",
                status_details="Rejected Pull Request successfully"
            )

        except Exception as e:
            print(f"Error rejecting merge request: {str(e)}")
            return RejectContributionOutputSchema(
                status_code=500,
                status_message="Failed",
                status_details=str(e)
            )


'''
mutation rejectContribution {
    rejectContribution(
        agentId: <agent_id>
        name: "<agent_name>"
        mergeRef: "<mergeRef>"
    ) {
        statusCode
        statusMessage
        statusDetails
    }
}
'''
