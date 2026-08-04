from graphene import Mutation, String

from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchAndInsertTenantDataSchema import FetchAndInsertTenantAgentsDataOutputSchema
from services.mcpClient.commonmcpClient import call_mcp_tool, ReauthRequiredError
from services.contributeService import upload_to_object_store
from services.agentAuthenticationServicegraphql import create_agent_authentication
from services.auth.agent_contribution_authorization import check_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR

FETCH_AGENT_MANIFESTS_TOOL = "fetch_agent_manifests"
FETCH_FEDERATED_AGENT_SECRETS_TOOL = "fetch_federated_agent_secrets"


async def _store_manifest(entry: dict) -> dict:
    contribution_id = entry.get("contribution_id")
    result = {
        "contribution_id": contribution_id,
        "agent_id": entry.get("agent_id"),
        "catalog_id": entry.get("catalog_id"),
    }

    manifest = entry.get("manifest")
    if not manifest:
        return {**result, "status": "skipped", "reason": entry.get("fetch_status")}

    try:
        await upload_to_object_store(
            content=manifest,
            file_name="manifest.json",
            file_path=f"contribution/agent/{contribution_id}/manifest/manifest.json",
        )
        return {**result, "status": "stored"}

    except Exception as exc:
        return {**result, "status": "failed", "reason": str(exc)}


async def _store_agent_secret(pool, secret_entry: dict) -> dict:
    result = {
        "agent_id": secret_entry.get("agentId"),
        "agent_authentication_id": secret_entry.get("agentAuthenticationId"),
        "name": secret_entry.get("name"),
    }

    auth_data = secret_entry.get("data")
    if secret_entry.get("statusCode") != 200 or not auth_data:
        return {**result, "status": "skipped", "reason": secret_entry.get("statusMessage")}

    try:
        new_agent_authentication_id = await create_agent_authentication(
            pool, {**auth_data, "agent_id": secret_entry.get("agentId")}
        )
        return {**result, "new_agent_authentication_id": new_agent_authentication_id, "status": "stored"}

    except Exception as exc:
        return {**result, "status": "failed", "reason": str(exc)}


async def _store_agent_secrets(pool, secrets_payload) -> list:
    if isinstance(secrets_payload, str):
        return [{"status": "failed", "reason": secrets_payload}]

    if not isinstance(secrets_payload, dict):
        return []

    results = secrets_payload.get("results") or []
    return [await _store_agent_secret(pool, item) for item in results]


class FetchAndInsertTenantAgentsData(Mutation):
    class Arguments:
        server_url = String(required=True)
        user_id = String()

    Output = FetchAndInsertTenantAgentsDataOutputSchema

    @check_roles_with_response(
        FetchAndInsertTenantAgentsDataOutputSchema,
        ADMIN, CONTRIBUTOR,
        unauthorized_kwargs={"is_error": True, "data": None, "content": []},
    )
    async def mutate(self, info, server_url, user_id=None):
        try:
            user = info.context.get("user") or {}
            resolved_user_id = user_id or user.get("username")

            tool_result = await call_mcp_tool(
                user_id=resolved_user_id,
                server_url=server_url,
                tool_name=FETCH_AGENT_MANIFESTS_TOOL,
                arguments={"tenant_id": None, "catalog_ids": None},
            )

            pool = await get_db_pool()
            if isinstance(pool, DBConnectionError):
                raise Exception(str(pool.error))

            entries = tool_result.data or []
            processed_manifests = [await _store_manifest(entry) for entry in entries]

            catalog_ids = sorted({entry["catalog_id"] for entry in entries if entry.get("catalog_id") is not None})

            processed_secrets = []
            if catalog_ids:
                secrets_result = await call_mcp_tool(
                    user_id=resolved_user_id,
                    server_url=server_url,
                    tool_name=FETCH_FEDERATED_AGENT_SECRETS_TOOL,
                    arguments={"catalog_ids": catalog_ids, "federated_tenant_ids": None},
                )
                processed_secrets = await _store_agent_secrets(pool, secrets_result.data)

            manifests_stored = sum(1 for p in processed_manifests if p["status"] == "stored")
            manifests_failed = sum(1 for p in processed_manifests if p["status"] == "failed")
            manifests_skipped = sum(1 for p in processed_manifests if p["status"] == "skipped")

            secrets_stored = sum(1 for p in processed_secrets if p["status"] == "stored")
            secrets_failed = sum(1 for p in processed_secrets if p["status"] == "failed")
            secrets_skipped = sum(1 for p in processed_secrets if p["status"] == "skipped")

            return FetchAndInsertTenantAgentsDataOutputSchema(
                status_code=200,
                status_message=(
                    f"Manifests: {manifests_stored} stored, {manifests_failed} failed, {manifests_skipped} skipped. "
                    f"Agent secrets: {secrets_stored} stored, {secrets_failed} failed, {secrets_skipped} skipped."
                ),
                is_error=tool_result.is_error,
                data={"manifests": processed_manifests, "agent_secrets": processed_secrets},
                content=tool_result.content,
            )

        except ReauthRequiredError as exc:
            return FetchAndInsertTenantAgentsDataOutputSchema(
                status_code=401,
                status_message=f"Re-authentication required: {str(exc)}",
                is_error=True,
                data=None,
                content=[],
            )
        except Exception as exc:
            return FetchAndInsertTenantAgentsDataOutputSchema(
                status_code=500,
                status_message=str(exc),
                is_error=True,
                data=None,
                content=[],
            )
