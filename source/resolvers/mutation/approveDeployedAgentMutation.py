from graphene import Mutation, Int, NonNull, Boolean
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.approveContributionSchema import ApproveContributionOutputSchema
from services.contributeService import fetch_from_object_store, get_contribution_id_by_agent_id
from services.createAgentEmbeddingsService import create_agent_embeddings

from services.auth.agent_contribution_authorization import check_roles_with_response
from services.auth.contibution_roles import ADMIN, REVIEWER

import os
from dotenv import load_dotenv

if os.path.exists(".env"):
    load_dotenv()


async def deactivate_agents_with_same_name(db_pool, agent_id: int):
    query = """
        UPDATE neump.agent
        SET is_active = FALSE,
            updated_at = now()
        WHERE name = (
            SELECT name
            FROM neump.agent
            WHERE agent_id = $1
            LIMIT 1
        )
        AND agent_id != $1
        AND is_active = TRUE
    """

    async with db_pool.acquire() as connection:
        await connection.execute(query, agent_id)


class ApproveDeployedAgentMutation(Mutation):
    class Arguments:
        agent_id = NonNull(Int)
        updated = Boolean(required=False, default_value=False)

    Output = ApproveContributionOutputSchema
    
    @check_roles_with_response(ApproveContributionOutputSchema, ADMIN, REVIEWER, unauthorized_kwargs={
        "status_details": "User not authorized to perform the action"})
    async def mutate(self, info, **kwargs):
        try:
            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            agent_id = kwargs["agent_id"]
            updated = kwargs.get("updated", False)
            contribution_id = await get_contribution_id_by_agent_id(db_pool, agent_id)

            if not contribution_id:
                return ApproveContributionOutputSchema(
                    status_code=404,
                    status_message="Failed",
                    status_details="Contribution ID not found for agent"
             )
            manifest = await fetch_from_object_store(
                file_path=f"contribution/agent/{contribution_id}/manifest/manifest.json",
                file_name="manifest.json"
            )

            if not manifest:
                return ApproveContributionOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details=f"Invalid manifest: {manifest}"
                )

            if os.getenv("SERVER_MODE") == "production" and not updated:
                await create_agent_embeddings({
                    "asset_id": f"agent_{agent_id}",
                    "manifest": manifest,
                })

            if updated:
                await deactivate_agents_with_same_name(db_pool, agent_id)

            return ApproveContributionOutputSchema(
                status_code=200,
                status_message="Success",
                status_details="Deployed agent embeddings created successfully"
            )

        except Exception as e:
            return ApproveContributionOutputSchema(
                status_code=500,
                status_message="Failed",
                status_details=str(e)
            )
