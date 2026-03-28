from graphene import Mutation, Int

from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.activateAgentContributionSchema import ActivateAgentContributionResponseSchema
from services.contributeService import (
    activate_agent_contribution,
    fetch_agent_details,
    fetch_from_object_store,
)
from services.manifestDetailsService import extract_activation_manifest_details


class ActivateAgentContributionMutation(Mutation):
    class Arguments:
        agent_id = Int(required=True)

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
                )

            contribution_id = str(agent.get("contribution_id"))
            file_path = f"contribution/agent/{contribution_id}/manifest/manifest.json"
            manifest_raw = await fetch_from_object_store(file_path=file_path, file_name="manifest.json")
            manifest_details = extract_activation_manifest_details(manifest_raw)

            updated = await activate_agent_contribution(db_pool, agent_id)

            if not updated:
                return ActivateAgentContributionResponseSchema(
                    status_code=500,
                    status_message="Failed to activate agent contribution",
                )

            return ActivateAgentContributionResponseSchema(
                status_code=200,
                status_message="Agent contribution activated successfully",
                image=manifest_details.get("image"),
                base_url=manifest_details.get("base_url"),
                dns=manifest_details.get("dns"),
                ingress_path=manifest_details.get("ingress_path"),
                invoke_path=manifest_details.get("invoke_path"),
                port=manifest_details.get("port"),
            )

        except Exception as e:
            print(str(e))
            return ActivateAgentContributionResponseSchema(
                status_code=500,
                status_message="Failed to activate agent contribution",
            )


'''
mutation ActivateAgentContribution {
    activateAgentContribution(agentId: <agent_id>) {
        statusCode
        statusMessage
        image
        baseUrl
        dns
        ingressPath
        invokePath
        port
    }
}
'''