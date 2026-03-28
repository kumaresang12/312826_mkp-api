import asyncio
from graphene import Mutation, String, Int, JSONString, Boolean
import os
from dotenv import load_dotenv
from schemas.graphql.deploySourceCodeContributionSchema import DeploySourceCodeContributionResponseSchema
from services.customRunDeployContribution import run_deploy_source_code_contribution

if os.path.exists(".env"):
    load_dotenv()

class DeploySourceCodeContributionMutation(Mutation):
    class Arguments:
        contribution_id = String(required=True)
        runtime_name = String(required=True)
        app_name = String(required=True)
        image = String(required=True)
        regcred_name = String(required=True)
        configmap_values = JSONString(required=True)
        dns = String(required=True)
        port = Int(required=True)
        ingress_path = String(required=True)
        invoke_path = String(required=False)
        namespace = String(required=True)
        has_ui = Boolean(required=False, default_value=False)

    Output = DeploySourceCodeContributionResponseSchema

    async def mutate(self, info, **kwargs):
        try:
            route = await run_deploy_source_code_contribution(
                payload={
                    "contribution_id": kwargs["contribution_id"],
                    "runtime_name": kwargs["runtime_name"],
                    "app_name": kwargs["app_name"],
                    "image": kwargs["image"],
                    "regcred_name": kwargs["regcred_name"],
                    "configmap_values": kwargs["configmap_values"],
                    "dns": kwargs["dns"],
                    "port": kwargs["port"],
                    "ingress_path": kwargs["ingress_path"],
                    "invoke_path": kwargs.get("invoke_path"),
                    "namespace": kwargs["namespace"],
                    "has_ui": kwargs.get("has_ui", False),
                    "update_manifest": True,
                }
            )

            return DeploySourceCodeContributionResponseSchema(
                status_code=200,
                status_message="Deployment completed",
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
        contributionId: "<contribution_id>"
        runtimeName: "<runtime_name>"
        appName: "<app_name>"
        image: "<image>"
        regcredName: "<regcred_name>"
        configmapValues: {<config_key>: <config_value>, <config_key>: <config_value>}
        dns: "<dns>"
        port: <port>
        ingressPath: "<ingress_path>"
        invokePath: "<invoke_path>"
        namespace: "<namespace>"
        hasUi: <has_ui>
    ) {
        statusCode
        statusMessage
        route
    }
}
'''