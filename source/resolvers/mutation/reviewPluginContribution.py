from graphene import Mutation, Int, NonNull
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.reviewContributionSchema import ReviewContributionOutputSchema
from services.contributeService import (
    update_plugin_review_status,
    fetch_plugin_details,
    build_contribution_repo_identifier,
    build_contribution_repo_name,
    get_scm_config_from_app_config,
)
from services.mcpService import create_repo_pr
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR

import os
from dotenv import load_dotenv

if(os.path.exists(".env")):
    load_dotenv()


class ReviewPluginContributionMutation(Mutation):
    class Arguments:
        plugin_id = NonNull(Int)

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

            plugin = await fetch_plugin_details(db_pool, kwargs["plugin_id"])
            if not plugin:
                return ReviewContributionOutputSchema(
                    status_code=404,
                    status_message="Failed",
                    status_details="Plugin contribution not found",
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

            plugin_name = plugin.get("name")
            plugin_branch = plugin.get("branch")

            if not plugin_name:
                return ReviewContributionOutputSchema(
                    status_code=400,
                    status_message="Failed",
                    status_details="Plugin name is missing",
                )

            if not plugin_branch:
                return ReviewContributionOutputSchema(
                    status_code=400,
                    status_message="Failed",
                    status_details="Plugin branch is missing",
                )

            repo_identifier = build_contribution_repo_identifier(organization, plugin_name, "plugin")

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
                branch=plugin_branch,
                title=f"{plugin_name} plugin contribution",
                description="",
                mcp_servers=MCP_SERVERS,
                scm_type=scm_type,
                repository=build_contribution_repo_name(plugin_name, "plugin"),
                namespace=scm.get("namespace"),
                workspace=scm.get("workspace"),
            )

            if not pr_details or pr_details.get("status") == "error" or not pr_details.get("data") or not pr_details["data"].get("merge_request_iid"):
                return ReviewContributionOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details=pr_details.get("message") if pr_details and pr_details.get("message") else "Merge Request creation failed",
                )

            updated = await update_plugin_review_status(
                db_pool=db_pool,
                plugin_id=kwargs["plugin_id"],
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
            print(f"Error creating plugin merge request: {str(e)}")
            return ReviewContributionOutputSchema(
                status_code=500,
                status_message="Failed",
                status_details=str(e)
            )


'''
mutation reviewPluginContribution {
    reviewPluginContribution(
        pluginId: <plugin_id>
    ) {
        statusCode
        statusMessage
        statusDetails
    }
}
'''
