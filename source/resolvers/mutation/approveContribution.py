from graphene import Mutation, String, Int, NonNull
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.approveContributionSchema import ApproveContributionOutputSchema
from services.contributeService import update_approve_status
from services.fetchSCMConfigService import fetch_scm_config
from services.mcpService import merge_repo_pr
from services.createAgentEmbeddingsService import create_agent_embeddings
from services.contributeService import fetch_from_object_store

import os
from dotenv import load_dotenv

if(os.path.exists(".env")):
    load_dotenv()

class ApproveContributionMutation(Mutation):
    class Arguments:
        agent_id = NonNull(Int)
        name = String()
        merge_ref = String()

    Output = ApproveContributionOutputSchema

    async def mutate(self, info, **kwargs):
        try:
            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            scm_details = await fetch_scm_config()
            scm = scm_details[0]

            base_url = scm.repo_url
            organization = scm.organization
            token_name = scm.token_name

            MCP_SERVERS = {
                "MCP_STORE": {
                    "url": f"{os.getenv('SCM_MCP_URL')}",
                    "transport": "streamable_http"
                }
            }

            scm_type = {
                "GitHub Enterprise": "github",
                "GitLab": "gitlab",
            }.get(scm.scm_name)

            merge_details = await merge_repo_pr(
                base_url=base_url,
                repo=f"{organization}/{kwargs["name"].replace(" ", "")}",
                token=token_name.strip(),
                merge_ref=kwargs["merge_ref"],
                mcp_servers=MCP_SERVERS,
                scm_type=scm_type
            )

            if not merge_details or merge_details.get("status") == "error" or not merge_details.get("data") or not merge_details["data"].get("target_branch"):
                return ApproveContributionOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details=merge_details.get("message") if merge_details and merge_details.get("message") else "Merging Pull Request failed",
                )

            updated, contribution_id = await update_approve_status(
                db_pool=db_pool,
                agent_id=kwargs["agent_id"],
                branch=merge_details["data"].get("target_branch")
            )

            if not updated:
                return ApproveContributionOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details="Merge Request status update failed"
                )
            
            manifest = await fetch_from_object_store(
                file_name="manifest.json", 
                file_path= f"contribution/agent/{contribution_id}/manifest/manifest.json"
            )
            
            if os.getenv('SERVER_MODE') == "production" and updated:
                await create_agent_embeddings({
                    "asset_id": f"agent_{kwargs["agent_id"]}",
                    "manifest": manifest,
                })

            return ApproveContributionOutputSchema(
                status_code=200,
                status_message="Success",
                status_details=f"Approved Pull Request successfully"
            )

        except Exception as e:
            print(f"Error merging merge request: {str(e)}")
            return ApproveContributionOutputSchema(
                status_code=500,
                status_message="Failed",
                status_details=str(e)
            )
        

'''
mutation approveContribution {
    approveContribution(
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