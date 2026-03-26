import asyncio
from graphene import Mutation, String, Int, JSONString
import os
from dotenv import load_dotenv
from schemas.graphql.deploySourceCodeContributionSchema import DeploySourceCodeContributionResponseSchema
from services.customRunDeployContribution import run_deploy_source_code_contribution

if os.path.exists(".env"):
    load_dotenv()

class DeploySourceCodeContributionMutation(Mutation):
    class Arguments:
        app_name = String(required=True)
        image = String(required=True)
        configmap_values = JSONString(required=True)
        dns = String(required=True)
        port = Int(required=True)
        path = String(required=True)
        namespace = String(required=True)

    Output = DeploySourceCodeContributionResponseSchema

    async def mutate(self, info, **kwargs):
        try:
            registry = os.getenv("IMAGE_REGISTRY_HOST")
            registry_username = os.getenv("IMAGE_REGISTRY_USERNAME")
            registry_password = os.getenv("IMAGE_REGISTRY_PASSWORD")

            asyncio.create_task(
                run_deploy_source_code_contribution(
                    payload={
                        "app_name": kwargs["app_name"],
                        "image": kwargs["image"],
                        "registry": registry,
                        "registry_username": registry_username,
                        "registry_password": registry_password,
                        "configmap_values": kwargs["configmap_values"],
                        "dns": kwargs["dns"],
                        "port": kwargs["port"],
                        "path": kwargs["path"],
                        "namespace": kwargs["namespace"],
                    }
                )
            )

            return DeploySourceCodeContributionResponseSchema(
                status_code=200,
                status_message="Deployment started"
            )

        except Exception as e:
            print(str(e))
            return DeploySourceCodeContributionResponseSchema(
                status_code=500,
                status_message="Failed to start deployment"
            )


'''
mutation DeploySourceCodeContribution {
    deploySourceCodeContribution(
        appName: "<app_name>"
        configmapValues: {<config_key>: <config_value>, <config_key>: <config_value>}
        dns: "<dns>"
        image: "<image>"
        namespace: "<namespace>"
        path: "<path>"
        port: <port>
    ) {
        statusCode
        statusMessage
    }
}
'''