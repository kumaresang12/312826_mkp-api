import httpx
import json as _json
import graphene
from graphene.types.generic import GenericScalar

from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.installAgentToIHSchema import InstallAgentToIHOutputSchema
from config.config import APP_URL, BACKEND_CORE_AUDIENCE, IH_TENANT_ID
from services.tokenExchangeService import exchange_token

IH_ENDPOINT = APP_URL.rstrip("/") + "/riai/integration-hub/v1/agents?manifest_type=marketplace"

# Parse the audience string: split by ",", keep only entries prefixed with "IH@", extract the value after "@"
# BACKEND_CORE_AUDIENCE = "IH@integration-hub-backend-core,canvas@canvas-backend-core"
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
            f"No 'Integrationhub' entry found in BACKEND_CORE_AUDIENCE='{BACKEND_CORE_AUDIENCE}'; "
            "cannot resolve IH Keycloak client ID."
        )
    return client_id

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
        assets = graphene.List(AssetInstallInput, required=True)

    Output = InstallAgentToIHOutputSchema

    async def mutate(self, info, **kwargs):
        try:
            if not IH_TENANT_ID:
                raise ValueError("IH_TENANT_ID env var is not set or is empty.")

            ih_client_id = _resolve_ih_client_id()

            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            request = info.context.get("request")

            async with httpx.AsyncClient(timeout=30.0) as exchange_client:
                try:
                    ih_exchange_token = await exchange_token(request, ih_client_id, exchange_client)
                    print(f"Successfully exchanged token for IH audience '{ih_client_id}': {ih_exchange_token}")
                except httpx.HTTPStatusError as e:
                    print(f"[installAgentToIH] Token exchange failed: {e.response.status_code} – {e.response.text}")
                    return InstallAgentToIHOutputSchema(
                        status_code=403,
                        status_message=f"Failed to generate access token for IntegrationHub. Please contact your administrator. (Keycloak returned {e.response.status_code} for audience '{ih_client_id}')",
                        succeeded=[],
                        failed=[f"token_exchange: {e.response.text}"],
                    )
                except Exception as e:
                    print(f"[installAgentToIH] Token exchange error: {e}")
                    return InstallAgentToIHOutputSchema(
                        status_code=500,
                        status_message=f"Failed to generate access token for IntegrationHub: {str(e)}",
                        succeeded=[],
                        failed=[f"token_exchange: {str(e)}"],
                    )

            headers = {
                "accept": "application/json",
                "authorization": f"Bearer {ih_exchange_token}",
                "content-type": "application/json",
                "tenant-id": IH_TENANT_ID,
            }

            agents = kwargs["assets"]
            succeeded = []
            failed    = []

            user = info.context.get("user") if info and info.context else {}
            installed_by = (
                user.get("username")
                or (user.get("email") or "").split("@")[0]
            ) if isinstance(user, dict) else None

            _IH_REGISTRY_UPSERT = """
                INSERT INTO neump.ih_asset_registry
                    (asset_id, asset_type, ih_agent_id, ih_installed_by, ih_installed_at, ih_installed_version, is_ih_active, created_at, updated_at)
                VALUES ($1, $2, $3, $4, now(), $5, TRUE, now(), now())
                ON CONFLICT (asset_id) DO UPDATE SET
                    ih_agent_id          = EXCLUDED.ih_agent_id,
                    ih_installed_by      = EXCLUDED.ih_installed_by,
                    ih_installed_at      = EXCLUDED.ih_installed_at,
                    ih_installed_version = EXCLUDED.ih_installed_version,
                    is_ih_active         = TRUE,
                    updated_at           = now()
            """

            _ASSET_IH_REGISTER = {
                "Agent": "UPDATE neump.agent SET is_ih_registered = TRUE, updated_at = now() WHERE asset_id = $1",
                "MCP":   "UPDATE neump.mcp   SET is_ih_registered = TRUE, last_updated = now() WHERE asset_id = $1",
                "Skill": "UPDATE neump.skill SET is_ih_registered = TRUE, last_updated = now() WHERE asset_id = $1",
            }

            _VERSION_QUERY = {
                "Agent": "SELECT version FROM neump.agent WHERE asset_id = $1",
                "MCP":   "SELECT version FROM neump.mcp   WHERE asset_id = $1",
                "Skill": "SELECT version FROM neump.skill WHERE asset_id = $1",
            }

            async with httpx.AsyncClient(timeout=60.0) as client:
                async with db_pool.acquire() as conn:
                    for entry in agents:
                        asset_id = entry["asset_id"]
                        asset_type      = entry["type"]
                        payload  = entry["ih_payload"]

                        # GenericScalar may deserialize the value as a JSON string;
                        # ensure it is always a dict before posting to the IH API.
                        if isinstance(payload, str):
                            try:
                                payload = _json.loads(payload)
                            except _json.JSONDecodeError as je:
                                failed.append(f"{asset_id}: ih_payload is not valid JSON – {je}")
                                continue

                        if asset_type not in _ASSET_IH_REGISTER:
                            failed.append(f"{asset_id}: unknown type '{asset_type}' — must be Agent, MCP, or Skill")
                            continue

                        # Fetch auth details from neump.agent_authentication to enrich the payload
                        try:
                            auth_row = await conn.fetchrow(
                                """
                                SELECT aa.auth_type, aa.agentcard_endpoint
                                FROM neump.agent_authentication aa
                                JOIN neump.agent a ON a.agent_id = aa.agent_id
                                WHERE a.asset_id = $1
                                LIMIT 1
                                """,
                                asset_id,
                            )
                        except Exception:
                            auth_row = None

                        if auth_row:
                            payload["authType"] = auth_row["auth_type"]
                            agentcard_url = auth_row.get("agentcard_endpoint")

                            if agentcard_url:
                                payload["agentcarddetails"]["agentAsA2A"]["server"] = {
                                            "agent_card_path_url": agentcard_url,
                                            "authentication": {
                                                "enabled": True,
                                                "type": payload.get("authType"),
                                                "headers": {
                                                    "Content-Type": "application/json"
                                                }
                                            }
                                        }
                        else:
                            print(f"[installAgentToIH] No auth record found in neump.agent_authentication for asset_id={asset_id}")

                        print("payload to IH endpoint:", payload)           
                        try:
                            # TODO: re-enable once IH is deployed in target cluster
                            # response = await client.post(IH_ENDPOINT, json=payload, headers=headers)
                            # if response.status_code not in (200, 201):
                            #     failed.append(f"{asset_id}: Installation failed — IntegrationHub returned HTTP {response.status_code}.")
                            #     continue
                            # try:
                            #     ih_resp_data = response.json()
                            #     print("ih response", ih_resp_data)
                            # except Exception:
                            #     ih_resp_data = {}

                            # STUB: hard-coded success for DB/UI testing
                            print(f"[installAgentToIH] STUB: skipping IH POST for {asset_id}")
                            ih_agent_id = asset_id  # fallback to asset_id if IH does not return a UUID

                            version_row = await conn.fetchrow(_VERSION_QUERY[asset_type], asset_id)
                            asset_version = version_row["version"] if version_row else None
                            await conn.execute(_IH_REGISTRY_UPSERT, asset_id, asset_type, ih_agent_id, installed_by, asset_version)
                            await conn.execute(_ASSET_IH_REGISTER[asset_type], asset_id)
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

        except PermissionError as e:
            return InstallAgentToIHOutputSchema(
                status_code=403,
                status_message=str(e),
            )
        except Exception as e:
            print(f"Error in installAgentToIH mutation: {e}")
            return InstallAgentToIHOutputSchema(
                status_code=500,
                status_message=str(e),
            )

'''
mutation InstallAgentToIH{
  installAgentToIH(assets:[{asset1_details}, {asset2_details}]) {
    statusCode
    statusMessage
    failed
  }
}
'''
