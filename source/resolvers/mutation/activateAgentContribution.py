from graphene import Mutation, Int, String
import os

from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.activateAgentContributionSchema import ActivateAgentContributionResponseSchema
from services.contributeService import (
    activate_agent_contribution,
    fetch_agent_details,
    fetch_from_object_store,
    get_scm_config_from_app_config,
)
from services.manifestDetailsService import extract_activation_manifest_details, decode_configmap_values
from services.customRunDeployContribution import deploy_chart_from_repo
from services.createAgentEmbeddingsService import create_agent_embeddings
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, REVIEWER


class ActivateAgentContributionMutation(Mutation):
    class Arguments:
        agent_id = Int(required=True)
        namespace = String(required=True)

    Output = ActivateAgentContributionResponseSchema

    @require_roles_with_response(ActivateAgentContributionResponseSchema, ADMIN, REVIEWER)
    async def mutate(self, info, **kwargs):
        try:
            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            agent_id = kwargs["agent_id"]
            agent = await fetch_agent_details(db_pool, agent_id)
            if not agent:
                return ActivateAgentContributionResponseSchema(
                    status_code=404,
                    status_message="Agent not found",
                )

            scm = await get_scm_config_from_app_config(db_pool)

            repo_name = (agent.get("repo_url")).split("/gitlab/")[1]

            deployed = await deploy_chart_from_repo(
                payload={
                    "app_name": agent.get("name"),
                    "namespace": kwargs["namespace"],
                    "repo": repo_name,
                    "branch": agent.get("branch"),
                    "token": scm["token_name"],
                    "base_url": scm["repo_url"],
                    "secret_name": f"riaimkp/{os.getenv('ENVIRONMENT')}/agent/authentication/{agent_id}",
                }
            )

            if not deployed:
                return ActivateAgentContributionResponseSchema(
                    status_code=500,
                    status_message="Failed to deploy helm",
                )

            if os.getenv('SERVER_MODE') == "production":
                contribution_id = str(agent.get("contribution_id"))
                file_path = f"contribution/agent/{contribution_id}/manifest/manifest.json"
                manifest_raw = await fetch_from_object_store(file_path=file_path, file_name="manifest.json")
                if not manifest_raw:
                    return ActivateAgentContributionResponseSchema(
                        status_code=500,
                        status_message="Manifest not found for agent contribution",
                    )

                embedding_response = await create_agent_embeddings({
                    "asset_id": f"agent_{agent_id}",
                    "manifest": manifest_raw,
                })
                if embedding_response.get("status_code") == 1:
                    return ActivateAgentContributionResponseSchema(
                        status_code=500,
                        status_message=embedding_response.get("status_message") or "Embedding creation failed",
                    )

            updated = await activate_agent_contribution(db_pool, agent_id)
            if not updated:
                return ActivateAgentContributionResponseSchema(
                    status_code=500,
                    status_message="Failed to activate agent contribution",
                )

            return ActivateAgentContributionResponseSchema(
                status_code=200,
                status_message="Agent contribution activated successfully",
            )

        except Exception as e:
            print(str(e))
            return ActivateAgentContributionResponseSchema(
                status_code=500,
                status_message="Failed to activate agent contribution",
            )


'''
mutation ActivateAgentContribution {
    activateAgentContribution(
        agentId: <agent_id>
        namespace: "<namespace>"
    ) {
        statusCode
        statusMessage
    }
}
'''