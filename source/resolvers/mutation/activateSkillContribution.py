import os

from graphene import Mutation, Int

from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.activateSkillContributionSchema import ActivateSkillContributionResponseSchema
from services.contributeService import (
    activate_skill_contribution,
    fetch_skill_details,
    fetch_from_object_store,
)
from services.createAgentEmbeddingsService import create_agent_embeddings
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, REVIEWER


class ActivateSkillContributionMutation(Mutation):
    class Arguments:
        skill_id = Int(required=True)

    Output = ActivateSkillContributionResponseSchema

    @require_roles_with_response(ActivateSkillContributionResponseSchema, ADMIN, REVIEWER)
    async def mutate(self, info, **kwargs):
        try:
            user = info.context.get("user") if info and info.context else {}
            updated_by = (
                user.get("username")
                or ((user.get("email") or "").split("@")[0] if isinstance(user, dict) else None)
            ) if isinstance(user, dict) else None

            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            skill_id = kwargs["skill_id"]
            skill = await fetch_skill_details(db_pool, skill_id)
            if not skill:
                return ActivateSkillContributionResponseSchema(
                    status_code=404,
                    status_message="Skill contribution not found",
                )

            current_status = (skill.get("status") or "").strip().lower()
            is_active = bool(skill.get("active"))
            if current_status != "approved" or not is_active:
                return ActivateSkillContributionResponseSchema(
                    status_code=400,
                    status_message="Skill contribution can be activated only when status is approved and active is true",
                )

            contribution_id = str(skill.get("contribution_id"))

            if os.getenv("SERVER_MODE") == "production":
                file_path = f"contribution/skill/{contribution_id}/manifest/manifest.json"
                manifest_raw = await fetch_from_object_store(file_path=file_path, file_name="manifest.json")
                if not manifest_raw:
                    return ActivateSkillContributionResponseSchema(
                        status_code=500,
                        status_message="Manifest not found for skill contribution",
                    )

                embedding_response = await create_agent_embeddings(
                    {
                        "asset_id": f"skill_{skill_id}",
                        "manifest": manifest_raw,
                    }
                )
                if embedding_response.get("status_code") == 1:
                    return ActivateSkillContributionResponseSchema(
                        status_code=500,
                        status_message=embedding_response.get("status_message") or "Embedding creation failed",
                    )

            updated = await activate_skill_contribution(db_pool, skill_id, updated_by=updated_by)
            if not updated:
                return ActivateSkillContributionResponseSchema(
                    status_code=500,
                    status_message="Failed to activate skill contribution",
                )

            return ActivateSkillContributionResponseSchema(
                status_code=200,
                status_message="Skill contribution activated successfully",
            )

        except Exception:
            return ActivateSkillContributionResponseSchema(
                status_code=500,
                status_message="Failed to activate skill contribution",
            )


'''
mutation ActivateSkillContribution {
    activateSkillContribution(
        skillId: <skill_id>
    ) {
        statusCode
        statusMessage
    }
}
'''
