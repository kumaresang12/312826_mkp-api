import uuid

from graphene import Mutation, String

from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchAndInsertTenantDataSchema import FetchAndInsertTenantAgentsDataOutputSchema
from services.mcpClient.commonmcpClient import call_mcp_tool, ReauthRequiredError
from services.contributeService import upload_to_object_store, create_agent
from services.addCatalogService import add_catalog
from services.addCatalogDataService import add_catalog_data
from services.auth.agent_contribution_authorization import check_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR

FETCH_AGENT_MANIFESTS_TOOL = "fetch_agent_manifests"


def _as_list(value):
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


async def _resolve_catalog_id(pool, catalog_info: dict):
    """Reuse add_catalog's own duplicate-name check instead of picking IDs
    ourselves; on a duplicate, look up the id it already found."""
    catalog_name = (catalog_info or {}).get("catalog_name")
    if not catalog_name:
        return None, "catalog_name missing from manifest"

    result = await add_catalog(pool, {
        "catalog_name": catalog_name,
        "catalog_description": catalog_info.get("catalog_description"),
    })

    if not result.get("error"):
        return result["catalog_id"], None

    if "already exists" not in result["error"]:
        return None, result["error"]

    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT catalog_id FROM neump.catalog WHERE LOWER(catalog_name) = LOWER($1)",
            catalog_name,
        )
    return (row["catalog_id"], None) if row else (None, "Existing catalog could not be looked up")


async def _resolve_catalog_data_id(pool, catalog_id: int, catalog_data_info: dict):
    catalog_data_name = (catalog_data_info or {}).get("catalog_data_name")
    if not catalog_data_name:
        return None, "catalog_data_name missing from manifest"

    result = await add_catalog_data(pool, {
        "catalog_id": catalog_id,
        "catalog_data_name": catalog_data_name,
        "is_active": catalog_data_info.get("is_active", True),
    })

    if not result.get("error"):
        return result["catalog_data_id"], None

    if "already exists" not in result["error"]:
        return None, result["error"]

    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT catalog_data_id FROM neump.catalog_data WHERE catalog_id = $1 AND LOWER(catalog_data_name) = LOWER($2)",
            catalog_id, catalog_data_name,
        )
    return (row["catalog_data_id"], None) if row else (None, "Existing catalog data could not be looked up")


def _patch_manifest_ids(manifest: dict, new_agent_id: int, new_contribution_id: str) -> dict:
    patched = dict(manifest)
    patched["agent_id"] = new_agent_id
    patched["contribution_id"] = new_contribution_id
    return patched


async def _migrate_entry(pool, entry: dict, created_by: str | None) -> dict:
    result = {
        "old_contribution_id": entry.get("contribution_id"),
        "old_agent_id": entry.get("agent_id"),
        "old_catalog_id": entry.get("catalog_id"),
    }

    manifest = entry.get("manifest")
    if not manifest:
        return {**result, "status": "skipped", "reason": entry.get("fetch_status")}

    try:
        # catalog_ids = []
        # for catalog_info in _as_list(manifest.get("catalog")):
        #     catalog_id, err = await _resolve_catalog_id(pool, catalog_info)
        #     if err:
        #         return {**result, "status": "failed", "reason": err}
        #     catalog_ids.append(catalog_id)

        # catalog_data_ids = []
        # for catalog_data_info in _as_list(manifest.get("catalog_data")):
        #     target_catalog_id = catalog_ids[0] if catalog_ids else None
        #     if target_catalog_id is None:
        #         return {**result, "status": "failed", "reason": "catalog_data present without a resolvable catalog_id"}
        #     catalog_data_id, err = await _resolve_catalog_data_id(pool, target_catalog_id, catalog_data_info)
        #     if err:
        #         return {**result, "status": "failed", "reason": err}
        #     catalog_data_ids.append(catalog_data_id)

        # new_contribution_id = str(uuid.uuid4())
        # agent_data = {
        #     **manifest,
        #     "contribution_id": new_contribution_id,
        #     "created_by": manifest.get("created_by") or created_by,
        #     "catalog_id": catalog_ids,
        #     "catalog_data_id": catalog_data_ids,
        # }

        # created, new_agent_id, reason = await create_agent(pool, **agent_data)
        # if not created:
        #     return {**result, "status": "failed", "reason": reason}

        # patched_manifest = _patch_manifest_ids(manifest, new_agent_id, new_contribution_id)
        await upload_to_object_store(
            content=manifest,
            file_name="manifest.json",
            file_path=f"contribution/agent/{contribution_id}/manifest/manifest.json",
        )

        return {
            **result,
            "status": "stored",
        }

    except Exception as exc:
        return {**result, "status": "failed", "reason": str(exc)}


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
            processed = [await _migrate_entry(pool, entry, created_by=resolved_user_id) for entry in entries]

            inserted = sum(1 for p in processed if p["status"] == "inserted")
            failed = sum(1 for p in processed if p["status"] == "failed")
            skipped = sum(1 for p in processed if p["status"] == "skipped")

            return FetchAndInsertTenantAgentsDataOutputSchema(
                status_code=200,
                status_message=f"Processed {len(processed)} agent(s): {inserted} inserted, {failed} failed, {skipped} skipped.",
                is_error=tool_result.is_error,
                data=processed,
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
