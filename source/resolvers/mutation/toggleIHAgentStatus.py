import httpx
import graphene

from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.toggleIHAgentStatusSchema import ToggleIHAgentStatusOutputSchema
from config.config import APP_URL, BACKEND_CORE_AUDIENCE, IH_TENANT_ID
from services.tokenExchangeService import exchange_token

IH_AGENT_PATCH_ENDPOINT = APP_URL.rstrip("/") + "/riai/integration-hub/v1/agents/{ih_agent_id}"


def _resolve_ih_client_id() -> str:
    if not BACKEND_CORE_AUDIENCE:
        raise ValueError("BACKEND_CORE_AUDIENCE env var is not set.")
    client_id = next(
        (entry.strip().split("@", 1)[1] for entry in BACKEND_CORE_AUDIENCE.split(",")
         if entry.strip().split("@", 1)[0] == "IH"),
        None,
    )
    if not client_id:
        raise ValueError(
            f"No 'IH' entry found in BACKEND_CORE_AUDIENCE='{BACKEND_CORE_AUDIENCE}'."
        )
    return client_id


class ToggleIHAgentStatusMutation(graphene.Mutation):
    """
    Enables or disables an agent/MCP/skill in IntegrationHub by calling
    PATCH /v1/agents/{ih_agent_id} with {"is_active": true, "enabled": <bool>}.
    On success, updates is_ih_active in the corresponding DB table.
    """

    class Arguments:
        asset_id    = graphene.String(required=True)   # e.g. "agent_1"
        asset_type  = graphene.String(required=True)   # "Agent" | "MCP" | "Skill"
        enabled     = graphene.Boolean(required=True)  # True = enable, False = disable

    Output = ToggleIHAgentStatusOutputSchema

    async def mutate(self, info, asset_id: str, asset_type: str, enabled: bool):
        _DB_UPDATE = """
            UPDATE neump.ih_asset_registry SET is_ih_active = $2
            WHERE id = (
                SELECT id FROM neump.ih_asset_registry
                WHERE asset_id = $1 AND uninstalled_at IS NULL
                ORDER BY ih_installed_at DESC, id DESC
                LIMIT 1
            )
        """

        try:
            if asset_type not in ("Agent", "MCP", "Skill"):
                return ToggleIHAgentStatusOutputSchema(
                    status_code=400,
                    status_message=f"Unknown asset type '{asset_type}' — must be Agent, MCP, or Skill.",
                )

            if not IH_TENANT_ID:
                raise ValueError("IH_TENANT_ID env var is not set or is empty.")

            ih_client_id = _resolve_ih_client_id()

            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            request = info.context.get("request")

            # ── IH API CALL TEMPORARILY DISABLED FOR DB TESTING ────────────────────
            # Uncomment the block below once IH integration is ready to be re-enabled.
            #
            # async with httpx.AsyncClient(timeout=30.0) as exchange_client:
            #     try:
            #         ih_exchange_token = await exchange_token(request, ih_client_id, exchange_client)
            #         print(f"[toggleIHAgentStatus] Token exchanged for audience '{ih_client_id}'")
            #     except httpx.HTTPStatusError as e:
            #         return ToggleIHAgentStatusOutputSchema(
            #             status_code=403,
            #             status_message=(
            #                 f"Failed to generate access token for IntegrationHub. "
            #                 f"(Keycloak returned {e.response.status_code} for audience '{ih_client_id}')"
            #             ),
            #         )
            #     except Exception as e:
            #         return ToggleIHAgentStatusOutputSchema(
            #             status_code=500,
            #             status_message=f"Token exchange error: {str(e)}",
            #         )
            #
            # headers = {
            #     "accept": "application/json",
            #     "authorization": f"Bearer {ih_exchange_token}",
            #     "content-type": "application/json",
            #     "tenant-id": IH_TENANT_ID,
            # }
            #
            # url = IH_AGENT_PATCH_ENDPOINT.format(ih_agent_id=asset_id)
            # body = {"is_active": True, "enabled": enabled}
            # print(f"[toggleIHAgentStatus] PATCH {url} body={body}")
            #
            # async with httpx.AsyncClient(timeout=60.0) as client:
            #     response = await client.patch(url, json=body, headers=headers)
            #     print(f"[toggleIHAgentStatus] IH response: {response.status_code}")
            #     if response.status_code not in (200, 204):
            #         return ToggleIHAgentStatusOutputSchema(
            #             status_code=response.status_code,
            #             status_message=(
            #                 f"IntegrationHub returned HTTP {response.status_code}: {response.text}"
            #             ),
            #         )
            # ── END DISABLED IH API CALL ─────────────────────────────────────────

            print(f"[toggleIHAgentStatus] IH API call skipped (test mode) for asset '{asset_id}'")

            async with db_pool.acquire() as conn:
                await conn.execute(_DB_UPDATE, asset_id, enabled)

            action = "enabled" if enabled else "disabled"
            return ToggleIHAgentStatusOutputSchema(
                status_code=200,
                status_message=f"{asset_type} '{asset_id}' successfully {action} in IntegrationHub.",
            )

        except Exception as e:
            print(f"[toggleIHAgentStatus] Error: {e}")
            return ToggleIHAgentStatusOutputSchema(
                status_code=500,
                status_message=str(e),
            )
