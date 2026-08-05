from graphene import Mutation, Int, NonNull
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.reviewContributionSchema import ReviewContributionOutputSchema
from services.contributeService import update_skill_review_status, fetch_skill_details, build_skill_repo_identifier, build_contribution_repo_name, get_scm_config_from_app_config
from services.mcpService import create_repo_pr
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR

import os
from dotenv import load_dotenv

if(os.path.exists(".env")):
    load_dotenv()


class ReviewSkillContributionMutation(Mutation):
    class Arguments:
        skill_id = NonNull(Int)

    Output = ReviewContributionOutputSchema

    @require_roles_with_response(ReviewContributionOutputSchema, ADMIN, CONTRIBUTOR)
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
                return ReviewContributionOutputSchema(
                    status_code=404,
                    status_message="Failed",
                    status_details="Skill contribution not found",
                )

            if (skill.get("type") or "").strip().lower() == "deployed":
                updated = await update_skill_review_status(
                    db_pool=db_pool,
                    skill_id=kwargs["skill_id"],
                    merge_ref="",
                    updated_by=updated_by,
                )

                if not updated:
                    return ReviewContributionOutputSchema(
                        status_code=500,
                        status_message="Failed",
                        status_details="Review status update failed",
                    )

                return ReviewContributionOutputSchema(
                    status_code=200,
                    status_message="Success",
                    status_details="Skill moved to review successfully",
                )

            scm = await get_scm_config_from_app_config(db_pool)

            base_url = scm["repo_url"]
            organization = scm["namespace"]
            token_name = scm["token"]

            MCP_SERVERS = {
                "MCP_STORE": {
                    "url": f"{os.getenv('SCM_MCP_URL')}",
                    "transport": "http"
                }
            }

            scm_type = scm.get("scm_type")

            skill_name = skill.get("name")
            skill_branch = skill.get("branch")

            if not skill_name:
                return ReviewContributionOutputSchema(
                    status_code=400,
                    status_message="Failed",
                    status_details="Skill name is missing",
                )

            if not skill_branch:
                return ReviewContributionOutputSchema(
                    status_code=400,
                    status_message="Failed",
                    status_details="Skill branch is missing",
                )

            repo_identifier = build_skill_repo_identifier(organization, skill_name)

            if not repo_identifier or "/" not in repo_identifier:
                return ReviewContributionOutputSchema(
                    status_code=400,
                    status_message="Failed",
                    status_details="Unable to build repository identifier",
                )

            pr_details = await create_repo_pr(
                base_url=base_url,
                repo=repo_identifier,
                token=token_name.strip(),
                branch=skill_branch,
                title=f"{skill_name} skill contribution",
                description="",
                mcp_servers=MCP_SERVERS,
                scm_type=scm_type,
                repository=build_contribution_repo_name(skill_name, "skill"),
                namespace=scm.get("namespace"),
                workspace=scm.get("workspace"),
            )

            if not pr_details or pr_details.get("status") == "error" or not pr_details.get("data") or not pr_details["data"].get("merge_request_iid"):
                return ReviewContributionOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details=pr_details.get("message") if pr_details and pr_details.get("message") else "Merge Request creation failed",
                )

            updated = await update_skill_review_status(
                db_pool=db_pool,
                skill_id=kwargs["skill_id"],
                merge_ref=str(pr_details["data"].get("merge_request_iid")),
                updated_by=updated_by,
            )

            if not updated:
                return ReviewContributionOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details="Merge Request status update failed"
                )

            return ReviewContributionOutputSchema(
                status_code=200,
                status_message="Success",
                status_details="Merge Request created successfully"
            )

        except Exception as e:
            print(f"Error creating skill merge request: {str(e)}")
            return ReviewContributionOutputSchema(
                status_code=500,
                status_message="Failed",
                status_details=str(e)
            )
