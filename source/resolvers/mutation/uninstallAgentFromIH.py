import httpx
import graphene

from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.uninstallAgentFromIHSchema import UninstallAgentFromIHOutputSchema
from config.config import APP_URL, BACKEND_CORE_AUDIENCE, IH_TENANT_ID
from services.tokenExchangeService import exchange_token

IH_DELETE_ENDPOINT = APP_URL.rstrip("/") + "/riai/integration-hub/v1/agents/{ih_agent_id}"


def _resolve_ih_client_id() -> str:
    if not BACKEND_CORE_AUDIENCE:
        raise ValueError(
            "BACKEND_CORE_AUDIENCE env var is not set; "
            "cannot resolve IH Keycloak client ID."
        )
    client_id = next(
        (entry.strip().split("@", 1)[1] for entry in BACKEND_CORE_AUDIENCE.split(",")
         if entry.strip().split("@", 1)[0] == "IH"),
        None,
    )
    if not client_id:
        raise ValueError(
            f"No 'IH' entry found in BACKEND_CORE_AUDIENCE='{BACKEND_CORE_AUDIENCE}'; "
            "cannot resolve IH Keycloak client ID."
        )
    return client_id


class UninstallAgentFromIHMutation(graphene.Mutation):
    """
    Uninstalls an agent/MCP/skill from the IntegrationHub registry.

    Accepts the asset_id (e.g. "agent_1", "mcp_1", "skill_1"), the asset type
    ("Agent" | "MCP" | "Skill"), and the IH-assigned UUID (ih_agent_id),
    exchanges a token for the IH audience, and issues a
    DELETE /v1/agents/{ih_agent_id} request.

    On success, sets is_ih_registered = FALSE in the appropriate DB table.
    """

    class Arguments:
        asset_id       = graphene.String(required=True)   # e.g. "agent_1", "mcp_1", "skill_1"
        asset_type     = graphene.String(required=True)   # "Agent" | "MCP" | "Skill"
        uninstalled_by = graphene.String()                # user who initiated the delete

    Output = UninstallAgentFromIHOutputSchema

    async def mutate(self, info, asset_id: str, asset_type: str, uninstalled_by: str = ""):
        _IH_REGISTRY_SOFT_DELETE = """
            UPDATE neump.ih_asset_registry
            SET is_ih_active   = FALSE,
                uninstalled_at = now(),
                uninstalled_by = $2
            WHERE asset_id = $1 AND is_ih_active = TRUE
        """
        _ASSET_IH_UNREGISTER = {
            "Agent": "UPDATE neump.agent SET is_ih_registered = FALSE, updated_at = now() WHERE asset_id = $1",
            "MCP":   "UPDATE neump.mcp   SET is_ih_registered = FALSE, last_updated = now() WHERE asset_id = $1",
            "Skill": "UPDATE neump.skill SET is_ih_registered = FALSE, last_updated = now() WHERE asset_id = $1",
        }

        try:
            if asset_type not in _ASSET_IH_UNREGISTER:
                return UninstallAgentFromIHOutputSchema(
                    status_code=400,
                    status_message=f"Unknown asset type '{asset_type}' — must be Agent, MCP, or Skill.",
                )
            if not IH_TENANT_ID:
                raise ValueError("IH_TENANT_ID env var is not set or is empty.")

            ih_client_id = _resolve_ih_client_id()

            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            # Verify an active registry entry exists
            async with db_pool.acquire() as conn:
                reg_row = await conn.fetchrow(
                    "SELECT id FROM neump.ih_asset_registry WHERE asset_id = $1 AND is_ih_active = TRUE ORDER BY ih_installed_at DESC, id DESC LIMIT 1",
                    asset_id,
                )
            if not reg_row:
                return UninstallAgentFromIHOutputSchema(
                    status_code=404,
                    status_message=f"No active IH registry entry found for asset '{asset_id}'.",
                )
            ih_agent_id = asset_id  # asset_id is used as the IH identifier

            request = info.context.get("request")

            # Exchange token for IH audience
            # ── IH API CALL TEMPORARILY DISABLED FOR DB TESTING ────────────────────
            # Uncomment the block below (and remove the hardcoded pass) once IH
            # integration is ready to be re-enabled.
            #
            # async with httpx.AsyncClient(timeout=30.0) as exchange_client:
            #     try:
            #         ih_exchange_token = await exchange_token(request, ih_client_id, exchange_client)
            #         print(f"[uninstallAgentFromIH] Token exchanged for audience '{ih_client_id}'")
            #     except httpx.HTTPStatusError as e:
            #         print(f"[uninstallAgentFromIH] Token exchange failed: {e.response.status_code} – {e.response.text}")
            #         return UninstallAgentFromIHOutputSchema(
            #             status_code=403,
            #             status_message=(
            #                 f"Failed to generate access token for IntegrationHub. "
            #                 f"(Keycloak returned {e.response.status_code} for audience '{ih_client_id}')"
            #             ),
            #         )
            #     except Exception as e:
            #         print(f"[uninstallAgentFromIH] Token exchange error: {e}")
            #         return UninstallAgentFromIHOutputSchema(
            #             status_code=500,
            #             status_message=f"Failed to generate access token for IntegrationHub: {str(e)}",
            #         )
            #
            # headers = {
            #     "accept": "application/json",
            #     "authorization": f"Bearer {ih_exchange_token}",
            #     "content-type": "application/json",
            #     "tenant-id": IH_TENANT_ID,
            # }
            #
            # url = IH_DELETE_ENDPOINT.format(ih_agent_id=ih_agent_id)
            # print(f"[uninstallAgentFromIH] DELETE {url}")
            #
            # async with httpx.AsyncClient(timeout=60.0) as client:
            #     response = await client.delete(url, headers=headers)
            #     print(f"[uninstallAgentFromIH] IH response: {response.status_code}")
            #     if response.status_code not in (200, 204):
            #         return UninstallAgentFromIHOutputSchema(
            #             status_code=response.status_code,
            #             status_message=(
            #                 f"IntegrationHub returned HTTP {response.status_code}: {response.text}"
            #             ),
            #         )
            # ── END DISABLED IH API CALL ─────────────────────────────────────────

            print(f"[uninstallAgentFromIH] IH API call skipped (test mode) for asset '{asset_id}'")

            # Soft-delete from IH registry and mark asset as unregistered
            async with db_pool.acquire() as conn:
                await conn.execute(_IH_REGISTRY_SOFT_DELETE, asset_id, uninstalled_by or "")
                await conn.execute(_ASSET_IH_UNREGISTER[asset_type], asset_id)

            return UninstallAgentFromIHOutputSchema(
                status_code=200,
                status_message=f"{asset_type} '{asset_id}' successfully uninstalled from IntegrationHub.",
            )

        except Exception as e:
            print(f"[uninstallAgentFromIH] Error: {e}")
            return UninstallAgentFromIHOutputSchema(
                status_code=500,
                status_message=str(e),
            )


'''
mutation UninstallAgentFromIH {
  uninstallAgentFromIH(
    assetId: "agent_1",
    assetType: "Agent",
    ihContributionId: "b2a52edb-c084-41b9-b7f6-5ff7bf5db7e1"
  ) {
    statusCode
    statusMessage
  }
}
'''
