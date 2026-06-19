import asyncio
from graphene import Mutation, String, Int, JSONString, Boolean
import os
from dotenv import load_dotenv
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.deploySourceCodeContributionSchema import DeploySourceCodeContributionResponseSchema
from services.contributeService import fetch_agent_details, get_scm_config_from_app_config
from services.customRunDeployContribution import run_deploy_source_code_contribution
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR

if os.path.exists(".env"):
    load_dotenv()

class DeploySourceCodeContributionMutation(Mutation):
    class Arguments:
        agent_id = Int(required=True)
        image = String(required=True)
        regcred_name = String(required=True)
        configmap_values = JSONString(required=True)
        dns = String(required=False)
        port = Int(required=True)
        invoke_path = String(required=False)
        namespace = String(required=True)
        has_ui = Boolean(required=False, default_value=False)

    Output = DeploySourceCodeContributionResponseSchema

    @require_roles_with_response(DeploySourceCodeContributionResponseSchema, ADMIN, CONTRIBUTOR)
    async def mutate(self, info, **kwargs):
        try:
            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            agent = await fetch_agent_details(
                db_pool=db_pool,
                agent_id=kwargs["agent_id"],
            )
            if not agent:
                return DeploySourceCodeContributionResponseSchema(
                    status_code=404,
                    status_message="Agent not found",
                    route=None,
                )

            agent_name = (agent.get("name") or "").lower().replace(" ", "")
            repo_name = (agent.get("repo_url")).split("/gitlab/")[1]

            scm = await get_scm_config_from_app_config(db_pool)

            deploy_result = await run_deploy_source_code_contribution(
                payload={
                    "agent_id": kwargs["agent_id"],
                    "contribution_id": str(agent.get("contribution_id")),
                    "app_name": agent.get("name"),
                    "image": kwargs["image"],
                    "regcred_name": kwargs["regcred_name"],
                    "configmap_values": kwargs["configmap_values"],
                    "port": kwargs["port"],
                    "invoke_path": kwargs.get("invoke_path"),
                    "namespace": kwargs["namespace"],
                    "has_ui": kwargs.get("has_ui", False),
                    "dns": kwargs.get("dns", ""),
                    "ingress_path": agent_name,
                    "repo": repo_name,
                    "branch": agent.get("branch"),
                    "token": scm["token_name"],
                    "base_url": scm["repo_url"]
                }
            )

            route = deploy_result.get("route")
            message = deploy_result.get("data")

            if not route:
                return DeploySourceCodeContributionResponseSchema(
                    status_code=500,
                    status_message=message or "Failed to generate helm",
                    route=None,
                )

            return DeploySourceCodeContributionResponseSchema(
                status_code=200,
                status_message=message or "Deployment completed",
                route=route,
            )

        except Exception as e:
            print(str(e))
            return DeploySourceCodeContributionResponseSchema(
                status_code=500,
                status_message="Failed to deploy",
                route=None,
            )


'''
mutation DeploySourceCodeContribution {
    deploySourceCodeContribution(
        agentId: <agent_id>
        image: "<image>"
        regcredName: "<regcred_name>"
        configmapValues: {<config_key>: <config_value>, <config_key>: <config_value>}
        port: <port>
        invokePath: "<invoke_path>"
        namespace: "<namespace>"
        hasUi: <has_ui>
        dns: "<dns>"
    ) {
        statusCode
        statusMessage
        route
    }
}
'''