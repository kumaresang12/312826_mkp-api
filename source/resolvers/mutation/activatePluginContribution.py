import os

from graphene import Mutation, Int

from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.activatePluginContributionSchema import ActivatePluginContributionResponseSchema
from services.contributeService import (
    activate_plugin_contribution,
    fetch_plugin_details,
    fetch_from_object_store,
)
from services.createAgentEmbeddingsService import create_agent_embeddings
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, REVIEWER


class ActivatePluginContributionMutation(Mutation):
    class Arguments:
        plugin_id = Int(required=True, name="plugin_id")

    Output = ActivatePluginContributionResponseSchema

    @require_roles_with_response(ActivatePluginContributionResponseSchema, ADMIN, REVIEWER)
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

            plugin_id = kwargs["plugin_id"]
            plugin = await fetch_plugin_details(db_pool, plugin_id)
            if not plugin:
                return ActivatePluginContributionResponseSchema(
                    status_code=404,
                    status_message="Plugin contribution not found",
                )

            current_status = (plugin.get("status") or "").strip().lower()
            is_active = bool(plugin.get("active"))
            if current_status != "approved" or not is_active:
                return ActivatePluginContributionResponseSchema(
                    status_code=400,
                    status_message="Plugin contribution can be activated only when status is approved and active is true",
                )

            contribution_id = str(plugin.get("contribution_id"))
            file_path = f"contribution/plugin/{contribution_id}/manifest/manifest.json"
            manifest_raw = await fetch_from_object_store(file_path=file_path, file_name="manifest.json")

            updated = await activate_plugin_contribution(db_pool, plugin_id, updated_by=updated_by)
            if not updated:
                return ActivatePluginContributionResponseSchema(
                    status_code=500,
                    status_message="Failed to activate plugin contribution",
                )

            if os.getenv("SERVER_MODE") == "production":
                await create_agent_embeddings(
                    {
                        "asset_id": f"plugin_{plugin_id}",
                        "manifest": manifest_raw,
                    }
                )

            return ActivatePluginContributionResponseSchema(
                status_code=200,
                status_message="Plugin contribution activated successfully",
            )

        except Exception:
            return ActivatePluginContributionResponseSchema(
                status_code=500,
                status_message="Failed to activate plugin contribution",
            )


'''
mutation ActivatePluginContribution {
    activatePluginContribution(
        plugin_id: <plugin_id>
    ) {
        statusCode
        statusMessage
    }
}
'''
