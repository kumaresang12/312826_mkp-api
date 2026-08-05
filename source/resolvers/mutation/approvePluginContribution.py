from graphene import Mutation, Int, NonNull
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.approveContributionSchema import ApproveContributionOutputSchema
from services.contributeService import (
    update_plugin_approve_status,
    fetch_plugin_details,
    build_contribution_repo_identifier,
    build_contribution_repo_name,
    get_scm_config_from_app_config,
)
from services.mcpService import merge_repo_pr
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, REVIEWER

import os
from dotenv import load_dotenv

if(os.path.exists(".env")):
    load_dotenv()


class ApprovePluginContributionMutation(Mutation):
    class Arguments:
        plugin_id = NonNull(Int)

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

            plugin = await fetch_plugin_details(db_pool, kwargs["plugin_id"])
            if not plugin:
                return ApproveContributionOutputSchema(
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
            merge_ref = plugin.get("merge_ref")

            if not plugin_name:
                return ApproveContributionOutputSchema(
                    status_code=400,
                    status_message="Failed",
                    status_details="Plugin name is missing",
                )

            if not merge_ref:
                return ApproveContributionOutputSchema(
                    status_code=400,
                    status_message="Failed",
                    status_details="Merge reference is missing",
                )

            repo_identifier = build_contribution_repo_identifier(organization, plugin_name, "plugin")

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
                repository=build_contribution_repo_name(plugin_name, "plugin"),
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

            updated = await update_plugin_approve_status(
                db_pool=db_pool,
                plugin_id=kwargs["plugin_id"],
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
            print(f"Error merging plugin merge request: {str(e)}")
            return ApproveContributionOutputSchema(
                status_code=500,
                status_message="Failed",
                status_details=str(e)
            )


'''
mutation approvePluginContribution {
    approvePluginContribution(
        plugin_id: <plugin_id>
    ) {
        statusCode
        statusMessage
        statusDetails
    }
}
'''
