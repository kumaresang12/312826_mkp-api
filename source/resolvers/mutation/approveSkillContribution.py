from graphene import Mutation, Int, NonNull
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.approveContributionSchema import ApproveContributionOutputSchema
from services.contributeService import update_skill_approve_status, fetch_skill_details, build_skill_repo_identifier, build_contribution_repo_name, get_scm_config_from_app_config
from services.mcpService import merge_repo_pr
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, REVIEWER

import os
from dotenv import load_dotenv

if(os.path.exists(".env")):
    load_dotenv()


class ApproveSkillContributionMutation(Mutation):
    class Arguments:
        skill_id = NonNull(Int)

    Output = ApproveContributionOutputSchema

    @require_roles_with_response(ApproveContributionOutputSchema, ADMIN, REVIEWER)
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
                return ApproveContributionOutputSchema(
                    status_code=404,
                    status_message="Failed",
                    status_details="Skill contribution not found",
                )

            if (skill.get("type") or "").strip().lower() == "deployed":
                updated = await update_skill_approve_status(
                    db_pool=db_pool,
                    skill_id=kwargs["skill_id"],
                    branch=None,
                    updated_by=updated_by,
                )

                if not updated:
                    return ApproveContributionOutputSchema(
                        status_code=500,
                        status_message="Failed",
                        status_details="Approval status update failed",
                    )

                return ApproveContributionOutputSchema(
                    status_code=200,
                    status_message="Success",
                    status_details="Skill approved successfully",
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
            merge_ref = skill.get("merge_ref")

            if not skill_name:
                return ApproveContributionOutputSchema(
                    status_code=400,
                    status_message="Failed",
                    status_details="Skill name is missing",
                )

            if not merge_ref:
                return ApproveContributionOutputSchema(
                    status_code=400,
                    status_message="Failed",
                    status_details="Merge reference is missing",
                )

            repo_identifier = build_skill_repo_identifier(organization, skill_name)

            if not repo_identifier or "/" not in repo_identifier:
                return ApproveContributionOutputSchema(
                    status_code=400,
                    status_message="Failed",
                    status_details="Unable to build repository identifier",
                )

            merge_details = await merge_repo_pr(
                base_url=base_url,
                repo=repo_identifier,
                token=token_name.strip(),
                merge_ref=merge_ref,
                mcp_servers=MCP_SERVERS,
                scm_type=scm_type,
                repository=build_contribution_repo_name(skill_name, "skill"),
                namespace=scm.get("namespace"),
                workspace=scm.get("workspace"),
            )

            merged_default_branch = (
                merge_details.get("data", {}).get("target_branch")
                if merge_details and isinstance(merge_details, dict)
                else None
            ) or (
                merge_details.get("data", {}).get("default_branch")
                if merge_details and isinstance(merge_details, dict)
                else None
            )

            if not merge_details or merge_details.get("status") == "error" or not merge_details.get("data") or not merged_default_branch:
                return ApproveContributionOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details=merge_details.get("message") if merge_details and merge_details.get("message") else "Merging Pull Request failed",
                )

            updated = await update_skill_approve_status(
                db_pool=db_pool,
                skill_id=kwargs["skill_id"],
                branch=merged_default_branch,
                updated_by=updated_by,
            )

            if not updated:
                return ApproveContributionOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details="Merge Request status update failed"
                )

            return ApproveContributionOutputSchema(
                status_code=200,
                status_message="Success",
                status_details="Approved Pull Request successfully"
            )

        except Exception as e:
            print(f"Error merging skill merge request: {str(e)}")
            return ApproveContributionOutputSchema(
                status_code=500,
                status_message="Failed",
                status_details=str(e)
            )
