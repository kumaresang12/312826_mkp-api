from graphene import Mutation, Int, String

from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.activateAgentContributionSchema import ActivateAgentContributionResponseSchema
from services.contributeService import (
    activate_agent_contribution,
    fetch_agent_details,
    fetch_from_object_store,
)
from services.manifestDetailsService import extract_activation_manifest_details
from services.customRunDeployContribution import run_deploy_source_code_contribution


class ActivateAgentContributionMutation(Mutation):
    class Arguments:
        agent_id = Int(required=True)
        namespace = String(required=True)
        regcred_name = String(required=True)

    Output = ActivateAgentContributionResponseSchema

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
                    route=None,
                )

            contribution_id = str(agent.get("contribution_id"))
            file_path = f"contribution/agent/{contribution_id}/manifest/manifest.json"
            manifest_raw = await fetch_from_object_store(file_path=file_path, file_name="manifest.json")
            manifest_details = extract_activation_manifest_details(manifest_raw)

            route = await run_deploy_source_code_contribution(
                payload={
                    "contribution_id": contribution_id,
                    "runtime_name": manifest_details.get("runtime_name"),
                    "app_name": agent.get("name"),
                    "image": manifest_details.get("image"),
                    "regcred_name": kwargs["regcred_name"],
                    "configmap_values": manifest_details.get("configmap_values") or {},
                    "dns": manifest_details.get("dns"),
                    "port": manifest_details.get("port"),
                    "ingress_path": manifest_details.get("ingress_path"),
                    "invoke_path": manifest_details.get("invoke_path"),
                    "namespace": kwargs["namespace"],
                    "has_ui": bool(manifest_details.get("has_ui", False)),
                    "update_manifest": False,
                }
            )

            updated = await activate_agent_contribution(db_pool, agent_id)

            if not updated:
                return ActivateAgentContributionResponseSchema(
                    status_code=500,
                    status_message="Failed to activate agent contribution",
                    route=None,
                )

            return ActivateAgentContributionResponseSchema(
                status_code=200,
                status_message="Agent contribution activated successfully",
                route=route,
            )

        except Exception as e:
            print(str(e))
            return ActivateAgentContributionResponseSchema(
                status_code=500,
                status_message="Failed to activate agent contribution",
                route=None,
            )


'''
mutation ActivateAgentContribution {
    activateAgentContribution(
        agentId: <agent_id>
        namespace: "<namespace>"
        regcredName: "<regcred_name>"
    ) {
        statusCode
        statusMessage
        route
    }
}
'''