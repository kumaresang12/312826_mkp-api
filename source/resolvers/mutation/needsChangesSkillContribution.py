from graphene import Mutation, Int, NonNull
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.needsChangesContributionSchema import NeedsChangesContributionOutputSchema
from services.contributeService import update_skill_status, fetch_skill_details
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, REVIEWER

import os
from dotenv import load_dotenv

if(os.path.exists(".env")):
    load_dotenv()


class NeedsChangesSkillContributionMutation(Mutation):
    class Arguments:
        skill_id = NonNull(Int)

    Output = NeedsChangesContributionOutputSchema

    @require_roles_with_response(NeedsChangesContributionOutputSchema, ADMIN, REVIEWER)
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

            skill = await fetch_skill_details(db_pool, kwargs["skill_id"])
            if not skill:
                return NeedsChangesContributionOutputSchema(
                    status_code=404,
                    status_message="Failed",
                    status_details="Skill contribution not found"
                )

            updated = await update_skill_status(
                db_pool=db_pool,
                skill_id=kwargs["skill_id"],
                status="needs_changes",
                updated_by=updated_by,
            )

            if not updated:
                return NeedsChangesContributionOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details="Need changes status update failed"
                )

            return NeedsChangesContributionOutputSchema(
                status_code=200,
                status_message="Success",
                status_details="Need changes status created successfully"
            )

        except Exception as e:
            print(f"Error creating skill need changes status: {str(e)}")
            return NeedsChangesContributionOutputSchema(
                status_code=500,
                status_message="Failed",
                status_details=str(e)
            )
