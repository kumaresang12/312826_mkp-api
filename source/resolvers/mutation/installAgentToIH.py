import os
import httpx
import graphene
from graphene.types.generic import GenericScalar

from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.installAgentToIHSchema import InstallAgentToIHOutputSchema

IH_ENDPOINT = (
    os.getenv("INTEGRATION_HUB_BASE_URL", "https://dev01.riai-le.accenture.com").rstrip("/")
    + "/riai/integration-hub/v1/agents?manifest_type=marketplace"
)


class AssetInstallInput(graphene.InputObjectType):
    asset_id   = graphene.String(required=True)    # e.g. "agent_1", "mcp_1", "skill_1"
    type       = graphene.String(required=True)    # "Agent" | "MCP" | "Skill"
    ih_payload = GenericScalar(required=True)      # manifest object for this asset


class InstallAgentToIHMutation(graphene.Mutation):
    """
    Installs one or more agents into the IntegrationHub registry.

    Each entry in `agents` contains the agent/mcp/skill IDs and the
    manifest payload for that specific agent.

    Steps:
      1. POST each ih_payload to the IH /agents endpoint.
      2. Only when ALL POSTs succeed: set isinstalled = TRUE for every
         agent (and optional mcp/skill) in the list.
    """

    class Arguments:
        assets = graphene.List(graphene.NonNull(AssetInstallInput), required=True)

    Output = InstallAgentToIHOutputSchema

    async def mutate(self, info, **kwargs):
        try:
            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            # Forward the caller's Bearer token to the IH API
            request     = info.context.get("request")
            auth_header = request.headers.get("authorization", "") if request else ""
            auth_token  = auth_header.removeprefix("Bearer ").strip()

            if not auth_token:
                raise ValueError("Authorization token is required to call the IntegrationHub API")

            headers = {
                "accept": "application/json",
                "authorization": f"Bearer {auth_token}",
                "content-type": "application/json",
                "tenant-id": os.getenv("IH_TENANT_ID", "ihtenant1"),
            }

            agents = kwargs["assets"]
            succeeded = []
            failed    = []

            _DB_UPDATE = {
                "Agent": "UPDATE neump.agent SET isinstalled = TRUE, updated_at = now() WHERE asset_id = $1",
                "MCP":   "UPDATE neump.mcp   SET isinstalled = TRUE, last_updated = now() WHERE asset_id = $1",
                "Skill": "UPDATE neump.skill SET isinstalled = TRUE, last_updated = now() WHERE asset_id = $1",
            }

            async with httpx.AsyncClient(timeout=30.0) as client:
                async with db_pool.acquire() as conn:
                    for entry in agents:
                        asset_id = entry["asset_id"]
                        typ      = entry["type"]
                        payload  = entry["ih_payload"]

                        if typ not in _DB_UPDATE:
                            failed.append(f"{asset_id}: unknown type '{typ}' — must be Agent, MCP, or Skill")
                            continue

                        try:
                            response = await client.post(IH_ENDPOINT, json=payload, headers=headers)

                            if response.status_code not in (200, 201):
                                failed.append(f"{asset_id}: IH status {response.status_code} – {response.text}")
                                continue

                            await conn.execute(_DB_UPDATE[typ], asset_id)
                            succeeded.append(asset_id)

                        except Exception as entry_err:
                            failed.append(f"{asset_id}: {str(entry_err)}")

            if failed and not succeeded:
                status_code = 500
            elif failed:
                status_code = 207   # partial success
            else:
                status_code = 200

            status_message = (
                f"{len(succeeded)} succeeded, {len(failed)} failed"
                if failed
                else f"{len(succeeded)} agent(s) installed successfully to IntegrationHub"
            )

            return InstallAgentToIHOutputSchema(
                status_code=status_code,
                status_message=status_message,
                succeeded=succeeded,
                failed=failed,
            )

        except Exception as e:
            print(f"Error in installAgentToIH mutation: {e}")
            return InstallAgentToIHOutputSchema(
                status_code=500,
                status_message=str(e),
            )
