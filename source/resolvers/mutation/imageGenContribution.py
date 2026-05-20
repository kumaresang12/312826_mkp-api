import asyncio
import os
from graphene import Mutation, Int, String
from dotenv import load_dotenv
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from services.fetchSCMConfigService import fetch_scm_config
from services.customRunDeployContribution import image_generation
from schemas.graphql.imageGenContributionSchema import ImageGenContributionResponseSchema
from services.contributeService import fetch_agent_details
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR

if os.path.exists(".env"):
    load_dotenv()

class ImageGenContributionMutation(Mutation):
    class Arguments:
        agent_id = Int(required=True)
        runtime_name = String(required=True)
        runtime_type = String(required=True)

    Output = ImageGenContributionResponseSchema

    @require_roles_with_response(ImageGenContributionResponseSchema, ADMIN, CONTRIBUTOR)
    async def mutate(self, info, **kwargs):
        try:
            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            agent = await fetch_agent_details(db_pool, kwargs["agent_id"])
            if not agent:
                return ImageGenContributionResponseSchema(
                    status_code=404,
                    status_message="Agent not found"
                )

            scm_details = await fetch_scm_config()
            if not scm_details:
                return ImageGenContributionResponseSchema(
                    status_code=404,
                    status_message="SCM config not found"
                )

            scm = scm_details[0]
            token = scm.token_name.strip()

            org_name = (scm.organization or "").strip()
            agent_name = (agent.get("name") or "").strip().lower().replace(" ", "-")

            image_name = f"{org_name}/{agent_name}" if org_name else agent_name
            image_tag = agent.get("version")

            if not image_tag:
                return ImageGenContributionResponseSchema(
                    status_code=400,
                    status_message="Agent version is not configured"
                )

            registry = os.getenv("IMAGE_REGISTRY_HOST")
            registry_username = os.getenv("IMAGE_REGISTRY_USERNAME")
            registry_password = os.getenv("IMAGE_REGISTRY_PASSWORD")

            if not registry or not registry_username or not registry_password:
                return ImageGenContributionResponseSchema(
                    status_code=500,
                    status_message="Registry credentials are not configured in environment"
                )

            asyncio.create_task(
                image_generation(
                    payload={
                        "repo_url": agent["repo_url"],
                        "branch": agent["branch"],
                        "token": token,
                        "image_name": image_name,
                        "image_tag": image_tag,
                        "registry": registry,
                        "registry_username": registry_username,
                        "registry_password": registry_password,
                        "user": agent["created_by"],
                        "contribution_id": str(agent["contribution_id"]),
                        "runtime_name": kwargs["runtime_name"],
                        "runtime_type": kwargs["runtime_type"],
                    },
                )
            )

            return ImageGenContributionResponseSchema(
                status_code=200,
                status_message="Image generation has started"
            )

        except Exception as e:
            print(str(e))
            return ImageGenContributionResponseSchema(
                status_code=500,
                status_message="Failed to start image generation"
            )


'''
mutation ImageGenContribution {
    imageGenContribution(
        agentId: <agent_id>
        runtimeName: "<runtime_name>"
        runtimeType: "<runtime_type>"
    ) {
        statusCode
        statusMessage
    }
}
'''