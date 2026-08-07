import json
import logging
import os
from uuid import uuid4

from graphene import Mutation, String, Int, List

from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchAndInsertTenantDataSchema import FetchAndInsertTenantAgentsDataOutputSchema
from services.mcpClient.commonmcpClient import call_mcp_tool, ReauthRequiredError
from services.contributeService import upload_to_object_store, create_agent as create_federated_agent_row
from services.agentAuthenticationServicegraphql import create_agent_authentication, update_agent_authentication
from services.createAgentEmbeddingsService import create_agent_embeddings
from services.auth.agent_contribution_authorization import check_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR

logger = logging.getLogger(__name__)

FETCH_AGENT_MANIFESTS_TOOL = "fetch_agent_manifests"
FETCH_FEDERATED_AGENT_SECRETS_TOOL = "fetch_federated_agent_secrets"
GET_FEDERATED_TENANT_ASSET_DETAILS_TOOL = "get_federated_tenant_asset_details"


def _normalize_id(value):
    """Coerce a source-tenant ID to a consistent hashable key (int where possible).

    Different upstream tools represent the same ID inconsistently (e.g.
    `get_federated_tenant_asset_details` returns `agentId` as an int, while
    `fetch_federated_agent_secrets` returns it as a string). Without normalizing, dict lookups
    across these old-ID -> new-ID maps silently miss due to the type mismatch (`1 != "1"` as
    dict keys), even though the IDs refer to the same row. Falls back to the original value
    if it can't be coerced to int (e.g. already None, or a non-numeric ID).
    """
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return value


def _remap_ids(old_ids, id_map: dict) -> list:
    """Translate a list of source-tenant IDs into local IDs using an old-ID -> new-ID map.

    IDs are normalized via `_normalize_id` before lookup; `id_map` is expected to already have
    normalized keys (see `_process_federated_tenant_assets`). Any old ID that has no entry in
    `id_map` (e.g. its parent row failed to sync) is silently dropped from the result, since a
    local agent can't reference an ID that doesn't exist locally.
    """
    if not old_ids:
        return []
    normalized_ids = [_normalize_id(old_id) for old_id in old_ids]
    return [id_map[nid] for nid in normalized_ids if nid in id_map]


async def _upsert_catalog(pool, entry: dict, federated_tenant_id):
    """Insert or update a `neump.catalog` row for one federated catalog entry.

    Matches an existing row by (catalog_name, federated_tenant_id). If found, updates its
    description/is_active in place and keeps its existing `catalog_id` (resync case). If not
    found, inserts a new row and lets the DB generate a fresh `catalog_id` (first-sync case).

    Returns a tuple of (resolved local catalog_id or None on failure, a result dict describing
    the outcome with status "updated" / "stored" / "failed").
    """
    old_catalog_id = entry.get("catalogId")
    catalog_name = entry.get("catalogName")
    result = {"catalog_id": old_catalog_id}

    try:
        async with pool.acquire() as conn:
            existing_catalog_id = await conn.fetchval(
                """
                SELECT catalog_id FROM neump.catalog
                WHERE LOWER(catalog_name) = LOWER($1) AND federated_tenant_id IS NOT DISTINCT FROM $2
                """,
                catalog_name, federated_tenant_id,
            )

            if existing_catalog_id:
                await conn.execute(
                    "UPDATE neump.catalog SET catalog_description = $1, is_active = $2 WHERE catalog_id = $3",
                    entry.get("catalogDescription"), entry.get("isActive"), existing_catalog_id,
                )
                logger.info("Catalog updated: catalog_id=%s, catalog_name=%s, federated_tenant_id=%s", existing_catalog_id, catalog_name, federated_tenant_id)
                return existing_catalog_id, {**result, "new_catalog_id": existing_catalog_id, "status": "updated"}

            new_catalog_id = await conn.fetchval(
                """
                INSERT INTO neump.catalog (catalog_name, catalog_description, is_active, federated_tenant_id)
                VALUES ($1, $2, $3, $4)
                RETURNING catalog_id
                """,
                catalog_name,
                entry.get("catalogDescription"),
                entry.get("isActive"),
                federated_tenant_id,
            )
        logger.info("Catalog stored: catalog_id=%s (old_catalog_id=%s), catalog_name=%s, federated_tenant_id=%s", new_catalog_id, old_catalog_id, catalog_name, federated_tenant_id)
        return new_catalog_id, {**result, "new_catalog_id": new_catalog_id, "status": "stored"}

    except Exception as exc:
        logger.error("Catalog upsert failed: catalog_name=%s, federated_tenant_id=%s, error=%s", catalog_name, federated_tenant_id, exc, exc_info=True)
        return None, {**result, "status": "failed", "reason": str(exc)}


async def _upsert_subcatalog(pool, entry: dict, new_catalog_id, federated_tenant_id):
    """Insert or update a `neump.catalog_data` row for one federated subcatalog entry.

    Requires the parent catalog's already-resolved local `new_catalog_id` (from `_upsert_catalog`
    via `catalog_id_map`); if that's missing, the subcatalog is skipped since it has nowhere to
    attach. Otherwise matches an existing row by (catalog_data_name, catalog_id, federated_tenant_id):
    if found, updates is_active/icon in place and keeps its existing `catalog_data_id` (resync
    case); if not found, inserts a new row (first-sync case).

    Returns a tuple of (resolved local catalog_data_id or None, a result dict describing the
    outcome with status "updated" / "stored" / "skipped" / "failed").
    """
    result = {"catalog_data_id": entry.get("catalogDataId"), "catalog_id": entry.get("catalogId")}

    if new_catalog_id is None:
        logger.warning("Subcatalog skipped (no catalog mapping): catalog_data_name=%s, source_catalog_id=%s", entry.get("catalogDataName"), entry.get("catalogId"))
        return None, {**result, "status": "skipped", "reason": "catalog mapping not found"}

    catalog_data_name = entry.get("catalogDataName")

    try:
        async with pool.acquire() as conn:
            existing_catalog_data_id = await conn.fetchval(
                """
                SELECT catalog_data_id FROM neump.catalog_data
                WHERE LOWER(catalog_data_name) = LOWER($1) AND catalog_id = $2 AND federated_tenant_id IS NOT DISTINCT FROM $3
                """,
                catalog_data_name, new_catalog_id, federated_tenant_id,
            )

            if existing_catalog_data_id:
                await conn.execute(
                    "UPDATE neump.catalog_data SET is_active = $1, icon = $2 WHERE catalog_data_id = $3",
                    entry.get("isActive"), entry.get("icon"), existing_catalog_data_id,
                )
                logger.info("Subcatalog updated: catalog_data_id=%s, catalog_data_name=%s, catalog_id=%s, federated_tenant_id=%s", existing_catalog_data_id, catalog_data_name, new_catalog_id, federated_tenant_id)
                return existing_catalog_data_id, {**result, "new_catalog_data_id": existing_catalog_data_id, "status": "updated"}

            new_catalog_data_id = await conn.fetchval(
                """
                INSERT INTO neump.catalog_data (catalog_id, catalog_data_name, is_active, icon, federated_tenant_id)
                VALUES ($1, $2, $3, $4, $5)
                RETURNING catalog_data_id
                """,
                new_catalog_id,
                catalog_data_name,
                entry.get("isActive"),
                entry.get("icon"),
                federated_tenant_id,
            )
        logger.info("Subcatalog stored: catalog_data_id=%s, catalog_data_name=%s, catalog_id=%s, federated_tenant_id=%s", new_catalog_data_id, catalog_data_name, new_catalog_id, federated_tenant_id)
        return new_catalog_data_id, {**result, "new_catalog_data_id": new_catalog_data_id, "status": "stored"}

    except Exception as exc:
        logger.error("Subcatalog upsert failed: catalog_data_name=%s, catalog_id=%s, federated_tenant_id=%s, error=%s", catalog_data_name, new_catalog_id, federated_tenant_id, exc, exc_info=True)
        return None, {**result, "status": "failed", "reason": str(exc)}


async def _upsert_federated_agent(pool, entry: dict, catalog_id_map: dict, catalog_data_id_map: dict, federated_tenant_id):
    """Insert or update a `neump.agent` row for one federated agent entry.

    Remaps the entry's `catalog_id`/`catalog_data_id` arrays to their local equivalents via
    `_remap_ids` before writing. Matches an existing row by (name, federated_tenant_id): if found,
    updates its business fields in place while preserving its existing `agent_id` AND
    `contribution_id` unchanged (resync case — this is what keeps the agent's identity and its
    S3 manifest path stable across repeated syncs). If not found, generates a fresh
    `contribution_id` and inserts a brand-new row via `contributeService.create_agent`
    (first-sync case).

    Returns a tuple of (local agent_id or None, contribution_id or None, a result dict describing
    the outcome with status "updated" / "stored" / "failed").
    """
    old_agent_id = entry.get("agentId")
    name = entry.get("name")
    result = {"agent_id": old_agent_id}

    remapped_catalog_ids = _remap_ids(entry.get("catalogId"), catalog_id_map)
    remapped_catalog_data_ids = _remap_ids(entry.get("catalogDataId"), catalog_data_id_map)

    try:
        async with pool.acquire() as conn:
            existing = await conn.fetchrow(
                """
                SELECT agent_id, contribution_id FROM neump.agent
                WHERE LOWER(name) = LOWER($1) AND federated_tenant_id IS NOT DISTINCT FROM $2
                """,
                name, federated_tenant_id,
            )

        if existing:
            new_agent_id = existing["agent_id"]
            new_contribution_id = existing["contribution_id"]

            usage = entry.get("usage")
            usage_json = json.dumps(usage) if usage is not None else None

            async with pool.acquire() as conn:
                await conn.execute(
                    """
                    UPDATE neump.agent
                    SET agent_type = $1, description = $2, audience = $3, version = $4, capabilities = $5,
                        domain_ids = $6, department_id = $7, repo_url = $8, branch = $9, a2a_compliant = $10,
                        mcp_compliant = $11, time_saved_per_exec = $12, cost_per_exec = $13, est_roi = $14,
                        est_time_per_month = $15, est_net_val_per_month = $16, created_by = $17,
                        catalog_id = $18, catalog_data_id = $19, usage = $20::jsonb, integration = $21
                    WHERE agent_id = $22
                    """,
                    entry.get("agentType"), entry.get("description"), entry.get("audience"), entry.get("version"),
                    entry.get("capabilities"), entry.get("domainIds"), entry.get("departmentId"),
                    entry.get("repoUrl"), entry.get("branch"), entry.get("a2aCompliant", True),
                    entry.get("mcpCompliant", False), entry.get("timeSavedPerExec", 0),
                    entry.get("costPerExec", 0), entry.get("estRoi", 0), entry.get("estTimePerMonth", 0),
                    entry.get("estNetValPerMonth", 0), entry.get("createdBy"),
                    remapped_catalog_ids, remapped_catalog_data_ids, usage_json, entry.get("integration"),
                    new_agent_id,
                )

            logger.info("Agent updated: agent_id=%s (old_agent_id=%s), name=%s, federated_tenant_id=%s", new_agent_id, old_agent_id, name, federated_tenant_id)
            return new_agent_id, new_contribution_id, {
                **result,
                "new_agent_id": new_agent_id,
                "new_contribution_id": new_contribution_id,
                "status": "updated",
            }

        new_contribution_id = str(uuid4())
        created, new_agent_id, reason = await create_federated_agent_row(
            pool,
            agent_type=entry.get("agentType"),
            contribution_id=new_contribution_id,
            name=name,
            description=entry.get("description"),
            audience=entry.get("audience"),
            version=entry.get("version"),
            capabilities=entry.get("capabilities"),
            domain_ids=entry.get("domainIds"),
            department_id=entry.get("departmentId"),
            repo_url=entry.get("repoUrl"),
            branch=entry.get("branch"),
            a2a_compliant=entry.get("a2aCompliant", True),
            mcp_compliant=entry.get("mcpCompliant", False),
            time_saved_per_exec=entry.get("timeSavedPerExec", 0),
            cost_per_exec=entry.get("costPerExec", 0),
            est_roi=entry.get("estRoi", 0),
            est_time_per_month=entry.get("estTimePerMonth", 0),
            est_net_val_per_month=entry.get("estNetValPerMonth", 0),
            created_by=entry.get("createdBy"),
            catalog_id=remapped_catalog_ids,
            catalog_data_id=remapped_catalog_data_ids,
            usage=entry.get("usage"),
            integration=entry.get("integration"),
            federated_tenant_id=federated_tenant_id,
        )

        if not created or not new_agent_id:
            logger.error("Agent insert failed: name=%s, federated_tenant_id=%s, reason=%s", name, federated_tenant_id, reason)
            return None, None, {**result, "status": "failed", "reason": reason}

        logger.info("Agent stored: agent_id=%s (old_agent_id=%s), name=%s, federated_tenant_id=%s", new_agent_id, old_agent_id, name, federated_tenant_id)
        return new_agent_id, new_contribution_id, {
            **result,
            "new_agent_id": new_agent_id,
            "new_contribution_id": new_contribution_id,
            "status": "stored",
        }

    except Exception as exc:
        logger.error("Agent upsert failed: name=%s, federated_tenant_id=%s, error=%s", name, federated_tenant_id, exc, exc_info=True)
        return None, None, {**result, "status": "failed", "reason": str(exc)}


async def _upsert_agent_authentication(pool, agent_id, data: dict):
    """Insert or update a `neump.agent_authentication` row, shared by both auth sources
    (asset-details auths and `fetch_federated_agent_secrets`).

    Matches an existing row by (agent_id, auth_type). If found, calls
    `update_agent_authentication` to refresh the DB columns and the underlying AWS secret in
    place, keeping the existing `agent_authentication_id`. If not found, calls
    `create_agent_authentication` to insert a new row and create a new AWS secret.

    Returns a tuple of (agent_authentication_id, "updated" | "stored").
    """
    auth_type = data.get("auth_type")

    async with pool.acquire() as conn:
        existing_id = await conn.fetchval(
            "SELECT agent_authentication_id FROM neump.agent_authentication WHERE agent_id = $1 AND auth_type = $2",
            agent_id, auth_type,
        )

    if existing_id:
        updated_id = await update_agent_authentication(pool, existing_id, {**data, "agent_id": agent_id})
        logger.info("Agent authentication updated: agent_authentication_id=%s, agent_id=%s, auth_type=%s", updated_id, agent_id, auth_type)
        return updated_id, "updated"

    new_id = await create_agent_authentication(pool, {**data, "agent_id": agent_id})
    logger.info("Agent authentication stored: agent_authentication_id=%s, agent_id=%s, auth_type=%s", new_id, agent_id, auth_type)
    return new_id, "stored"


async def _store_federated_agent_auth(pool, new_agent_id, auth_entry: dict, agent_type=None) -> dict:
    """Build the DB-shaped auth data for one agent-authentication entry from
    `get_federated_tenant_asset_details` and upsert it via `_upsert_agent_authentication`.

    `agent_type` is passed in from the parent agent entry (rather than trusted from `auth_entry`
    alone) because `create_agent_authentication` requires that field to be present, and the
    asset-details auth payload doesn't always include it.

    Returns a result dict describing the outcome (status "updated" / "stored" / "failed").
    """
    result = {
        "agent_id": new_agent_id,
        "agent_authentication_id": auth_entry.get("agentAuthenticationId"),
    }

    try:
        new_agent_authentication_id, status = await _upsert_agent_authentication(
            pool,
            new_agent_id,
            {
                "agent_type": agent_type or auth_entry.get("agentType"),
                "auth_type": auth_entry.get("authType"),
                "username": auth_entry.get("username"),
                "password": auth_entry.get("password"),
                "client_id": auth_entry.get("clientId"),
                "client_secret": auth_entry.get("clientSecret"),
                "token": auth_entry.get("token"),
            },
        )
        return {**result, "new_agent_authentication_id": new_agent_authentication_id, "status": status}

    except Exception as exc:
        logger.error("Agent authentication upsert failed (asset-details): agent_id=%s, auth_type=%s, error=%s", new_agent_id, auth_entry.get("authType"), exc, exc_info=True)
        return {**result, "status": "failed", "reason": str(exc)}


async def _process_federated_tenant_assets(pool, payload, federated_tenant_id) -> dict:
    """Orchestrate the sync of one `get_federated_tenant_asset_details` payload into the local DB.

    Processes catalogs, then subcatalogs, then agents (and each agent's nested authentications),
    in that dependency order, since each stage needs the local IDs resolved by the previous one:
    subcatalogs need `catalog_id_map` to attach to their parent catalog, agents need
    `catalog_id_map`/`catalog_data_id_map` to remap their catalog references, and agent
    authentications need `agent_id_map` to attach to their parent agent.

    Returns a dict with the per-entity result lists (for the API response) plus the in-memory
    old-ID -> new-ID maps (`catalog_id_map`, `catalog_data_id_map`, `agent_id_map`,
    `agent_contribution_id_map`, `agent_type_map`) that downstream manifest/secret processing
    needs to link back to the right local rows.
    """
    empty = {
        "catalogs": [],
        "subcatalogs": [],
        "agents": [],
        "agent_authentications": [],
        "catalog_id_map": {},
        "catalog_data_id_map": {},
        "agent_id_map": {},
        "agent_contribution_id_map": {},
        "agent_type_map": {},
    }

    if not isinstance(payload, dict):
        logger.warning("get_federated_tenant_asset_details returned a non-dict payload (type=%s); nothing to process.", type(payload).__name__)
        return empty

    catalog_entries = payload.get("catalog_data") or []
    subcatalog_entries = payload.get("subcatalog_data") or []
    agent_entries = payload.get("agent_data") or []

    logger.info(
        "get_federated_tenant_asset_details payload received: keys=%s, catalog_data=%d, subcatalog_data=%d, agent_data=%d",
        list(payload.keys()), len(catalog_entries), len(subcatalog_entries), len(agent_entries),
    )

    catalog_id_map = {}
    processed_catalogs = []
    for entry in catalog_entries:
        new_catalog_id, processed = await _upsert_catalog(pool, entry, federated_tenant_id)
        processed_catalogs.append(processed)
        old_catalog_id = _normalize_id(entry.get("catalogId"))
        if new_catalog_id is not None and old_catalog_id is not None:
            catalog_id_map[old_catalog_id] = new_catalog_id

    catalog_data_id_map = {}
    processed_subcatalogs = []
    for entry in subcatalog_entries:
        new_catalog_id = catalog_id_map.get(_normalize_id(entry.get("catalogId")))
        new_catalog_data_id, processed = await _upsert_subcatalog(pool, entry, new_catalog_id, federated_tenant_id)
        processed_subcatalogs.append(processed)
        old_catalog_data_id = _normalize_id(entry.get("catalogDataId"))
        if new_catalog_data_id is not None and old_catalog_data_id is not None:
            catalog_data_id_map[old_catalog_data_id] = new_catalog_data_id

    agent_id_map = {}
    agent_contribution_id_map = {}
    agent_type_map = {}
    processed_agents = []
    processed_agent_authentications = []
    for entry in agent_entries:
        new_agent_id, new_contribution_id, processed = await _upsert_federated_agent(
            pool, entry, catalog_id_map, catalog_data_id_map, federated_tenant_id
        )
        processed_agents.append(processed)

        old_agent_id = _normalize_id(entry.get("agentId"))
        if new_agent_id is not None and old_agent_id is not None:
            agent_id_map[old_agent_id] = new_agent_id
            agent_contribution_id_map[old_agent_id] = new_contribution_id
            agent_type_map[old_agent_id] = entry.get("agentType")

            for auth_entry in entry.get("agentAuthentications") or []:
                processed_agent_authentications.append(
                    await _store_federated_agent_auth(
                        pool, new_agent_id, auth_entry, agent_type=entry.get("agentType")
                    )
                )

    return {
        "catalogs": processed_catalogs,
        "subcatalogs": processed_subcatalogs,
        "agents": processed_agents,
        "agent_authentications": processed_agent_authentications,
        "catalog_id_map": catalog_id_map,
        "catalog_data_id_map": catalog_data_id_map,
        "agent_id_map": agent_id_map,
        "agent_contribution_id_map": agent_contribution_id_map,
        "agent_type_map": agent_type_map,
    }


async def _store_manifest_embedding(new_agent_id, manifest: dict) -> tuple[str, str | None]:
    """Create/refresh the Milvus vector embedding for one agent's manifest, mirroring the same
    `create_agent_embeddings` call used by `activateAgentContribution`/`approveDeployedAgentMutation`
    on the normal contribution flow, so federated agents become searchable via `catalogSearch` too.

    Only runs when `SERVER_MODE=production` (matching the existing convention elsewhere) and when
    the manifest's agent was actually resolved to a local `agent_id` this run. The embedding is
    keyed by `asset_id=f"agent_{new_agent_id}"`, the same convention used by `neump.agent.asset_id`
    and looked up by `catalogSearchQuery`, so re-running this for the same agent naturally
    overwrites (rather than duplicates) its vector in the collection.

    Returns a tuple of (status, reason) where status is "stored" / "skipped" / "failed".
    """
    if new_agent_id is None:
        return "skipped", "agent mapping not found"

    if os.getenv("SERVER_MODE") != "production":
        return "skipped", "SERVER_MODE is not production"

    try:
        embedding_response = await create_agent_embeddings({
            "asset_id": f"agent_{new_agent_id}",
            "manifest": manifest,
        })
        if embedding_response.get("status_code") == 1:
            return "failed", embedding_response.get("status_message") or "Embedding creation failed"
        return "stored", None

    except Exception as exc:
        return "failed", str(exc)


async def _store_manifest(entry: dict, agent_id_map: dict, agent_contribution_id_map: dict) -> dict:
    """Upload one manifest (from `fetch_agent_manifests`) to the object store under its agent's
    resolved local `contribution_id`, and refresh its Milvus embedding for semantic search.

    Manifests have no name/row to match on in the DB — they're keyed purely by `contribution_id`
    in the S3 path. Since `agent_contribution_id_map` already resolves to either the agent's
    existing contribution_id (resync) or a freshly generated one (first sync), uploading always
    targets the same path for a given agent across runs, so a resync naturally overwrites the
    manifest content in place instead of creating a duplicate object. If the agent has no mapping
    (orphan manifest with no matching synced agent this run), a fresh `contribution_id` is
    generated just so the manifest has somewhere to go (embedding creation is skipped in that case,
    since there's no local `agent_id` to key it by).

    Returns a result dict describing the outcome (status "stored" / "skipped" / "failed" for the
    S3 upload, plus a separate `embedding_status` / `embedding_reason` for the Milvus embedding).
    """
    old_agent_id = _normalize_id(entry.get("agent_id"))
    result = {
        "contribution_id": entry.get("contribution_id"),
        "agent_id": old_agent_id,
        "catalog_id": entry.get("catalog_id"),
    }

    manifest = entry.get("manifest")
    if not manifest:
        logger.warning("Manifest skipped (no manifest content): agent_id=%s, contribution_id=%s, fetch_status=%s", old_agent_id, entry.get("contribution_id"), entry.get("fetch_status"))
        return {**result, "status": "skipped", "reason": entry.get("fetch_status")}

    new_agent_id = agent_id_map.get(old_agent_id)
    new_contribution_id = agent_contribution_id_map.get(old_agent_id)
    if new_contribution_id is None:
        new_contribution_id = str(uuid4())
        result["agent_mapping"] = "not_found"
        logger.warning("Manifest has no agent mapping, using fresh contribution_id: old_agent_id=%s, new_contribution_id=%s", old_agent_id, new_contribution_id)

    try:
        await upload_to_object_store(
            content=manifest,
            file_name="manifest.json",
            file_path=f"contribution/agent/{new_contribution_id}/manifest/manifest.json",
        )
        logger.info("Manifest stored: agent_id=%s (old_agent_id=%s), contribution_id=%s", new_agent_id, old_agent_id, new_contribution_id)

        embedding_status, embedding_reason = await _store_manifest_embedding(new_agent_id, manifest)
        if embedding_status == "failed":
            logger.error("Manifest embedding failed: agent_id=%s, reason=%s", new_agent_id, embedding_reason)
        else:
            logger.info("Manifest embedding %s: agent_id=%s, reason=%s", embedding_status, new_agent_id, embedding_reason)

        return {
            **result,
            "new_contribution_id": new_contribution_id,
            "new_agent_id": new_agent_id,
            "status": "stored",
            "embedding_status": embedding_status,
            "embedding_reason": embedding_reason,
        }

    except Exception as exc:
        logger.error("Manifest store failed: old_agent_id=%s, contribution_id=%s, error=%s", old_agent_id, new_contribution_id, exc, exc_info=True)
        return {**result, "new_contribution_id": new_contribution_id, "status": "failed", "reason": str(exc)}


async def _store_agent_secret(pool, secret_entry: dict, agent_id_map: dict, agent_type_map: dict) -> dict:
    """Upsert one agent-authentication secret (from `fetch_federated_agent_secrets`) via
    `_upsert_agent_authentication`.

    Skipped if the source tool reported a non-200 status / no data for this entry, or if the
    entry's old `agentId` has no entry in `agent_id_map` (its agent failed to sync this run).
    Falls back to `agent_type_map` for the required `agent_type` field if the secrets payload
    doesn't already include one, guarding against the same missing-field failure class fixed for
    the asset-details auth flow.

    Returns a result dict describing the outcome (status "updated" / "stored" / "skipped" / "failed").
    """
    old_agent_id = _normalize_id(secret_entry.get("agentId"))
    result = {
        "agent_id": old_agent_id,
        "agent_authentication_id": secret_entry.get("agentAuthenticationId"),
        "name": secret_entry.get("name"),
    }

    auth_data = secret_entry.get("data")
    if secret_entry.get("statusCode") != 200 or not auth_data:
        logger.warning("Agent secret skipped: agent_id=%s, reason=%s", old_agent_id, secret_entry.get("statusMessage"))
        return {**result, "status": "skipped", "reason": secret_entry.get("statusMessage")}

    new_agent_id = agent_id_map.get(old_agent_id)
    if new_agent_id is None:
        logger.warning("Agent secret skipped (no agent mapping): old_agent_id=%s", old_agent_id)
        return {**result, "status": "skipped", "reason": "agent mapping not found"}

    if not auth_data.get("agent_type"):
        auth_data = {**auth_data, "agent_type": agent_type_map.get(old_agent_id)}

    try:
        new_agent_authentication_id, status = await _upsert_agent_authentication(pool, new_agent_id, auth_data)
        return {
            **result,
            "new_agent_id": new_agent_id,
            "new_agent_authentication_id": new_agent_authentication_id,
            "status": status,
        }

    except Exception as exc:
        logger.error("Agent secret upsert failed: old_agent_id=%s, new_agent_id=%s, error=%s", old_agent_id, new_agent_id, exc, exc_info=True)
        return {**result, "status": "failed", "reason": str(exc)}


class FetchAndInsertTenantAgentsData(Mutation):
    """GraphQL mutation that syncs (or resyncs) catalogs, subcatalogs, agents, agent
    authentications, manifests, and secrets from a federated tenant's cluster into the local
    database, tagging every local row with `federated_tenant_id` so it stays scoped to that
    tenant. Safe to run repeatedly for the same tenant: existing rows are matched by natural key
    and updated in place rather than duplicated (see `_process_federated_tenant_assets`).
    """

    class Arguments:
        server_url = String(required=True)
        user_id = String()
        catalog_ids = List(Int)
        federated_tenant_id = Int()

    Output = FetchAndInsertTenantAgentsDataOutputSchema

    @check_roles_with_response(
        FetchAndInsertTenantAgentsDataOutputSchema,
        ADMIN, CONTRIBUTOR,
        unauthorized_kwargs={"is_error": True, "data": None, "content": []},
    )
    async def mutate(self, info, server_url, user_id=None, catalog_ids=None, federated_tenant_id=None):
        """Run the full sync: fetch federated assets, manifests, and secrets, and upsert them
        into the local DB/object store/secret store scoped to `federated_tenant_id`.

        Order of operations:
        1. Reject the request outright if `federated_tenant_id` is null — this must never fall
           back to matching/overwriting home-tenant (NULL-tenant) rows.
        2. Call `get_federated_tenant_asset_details` and upsert catalogs -> subcatalogs -> agents
           -> agent authentications via `_process_federated_tenant_assets`, building the
           old-ID -> new-ID maps needed by the next steps.
        3. Call `fetch_agent_manifests`, store each manifest under its agent's resolved
           `contribution_id`, and (in production) refresh its Milvus embedding via
           `create_agent_embeddings` so the agent becomes searchable through `catalogSearch`.
        4. If `catalog_ids` was supplied, call `fetch_federated_agent_secrets` and upsert each
           secret under its agent's resolved `agent_id`.
        5. Return aggregated stored/updated/failed/skipped counts for every entity type.
        """
        if federated_tenant_id is None:
            logger.warning("fetchAndInsertTenantAgentsData rejected: federated_tenant_id was not provided.")
            return FetchAndInsertTenantAgentsDataOutputSchema(
                status_code=400,
                status_message="federated_tenant_id is required and cannot be null. Please send a valid federated_tenant_id.",
                is_error=True,
                data=None,
                content=[],
            )

        try:
            user = info.context.get("user") or {}
            resolved_user_id = user_id or user.get("username")

            logger.info(
                "fetchAndInsertTenantAgentsData started: federated_tenant_id=%s, catalog_ids=%s, user_id=%s",
                federated_tenant_id, catalog_ids, resolved_user_id,
            )

            pool = await get_db_pool()
            if isinstance(pool, DBConnectionError):
                raise Exception(str(pool.error))

            asset_details_result = await call_mcp_tool(
                user_id=resolved_user_id,
                server_url=server_url,
                tool_name=GET_FEDERATED_TENANT_ASSET_DETAILS_TOOL,
                arguments={"catalog_ids": catalog_ids},
            )
            processed_assets = await _process_federated_tenant_assets(
                pool, asset_details_result.data, federated_tenant_id
            )
            agent_id_map = processed_assets["agent_id_map"]
            agent_contribution_id_map = processed_assets["agent_contribution_id_map"]
            agent_type_map = processed_assets["agent_type_map"]

            logger.info(
                "Processed federated assets for federated_tenant_id=%s: %d catalogs, %d subcatalogs, "
                "%d agents, %d agent authentications.",
                federated_tenant_id,
                len(processed_assets["catalogs"]),
                len(processed_assets["subcatalogs"]),
                len(processed_assets["agents"]),
                len(processed_assets["agent_authentications"]),
            )

            tool_result = await call_mcp_tool(
                user_id=resolved_user_id,
                server_url=server_url,
                tool_name=FETCH_AGENT_MANIFESTS_TOOL,
                arguments={"catalog_ids": catalog_ids, "federated_tenant_id": None},
            )

            entries = tool_result.data or []
            processed_manifests = [
                await _store_manifest(entry, agent_id_map, agent_contribution_id_map) for entry in entries
            ]

            logger.info("Processed %d manifests for federated_tenant_id=%s.", len(processed_manifests), federated_tenant_id)

            processed_secrets = []
            if catalog_ids:
                secrets_result = await call_mcp_tool(
                    user_id=resolved_user_id,
                    server_url=server_url,
                    tool_name=FETCH_FEDERATED_AGENT_SECRETS_TOOL,
                    arguments={"catalog_ids": catalog_ids, "federated_tenant_ids": None},
                )
                secrets_payload = secrets_result.data
                if isinstance(secrets_payload, dict):
                    results = secrets_payload.get("results") or []
                    processed_secrets = [
                        await _store_agent_secret(pool, item, agent_id_map, agent_type_map) for item in results
                    ]
                elif isinstance(secrets_payload, str):
                    processed_secrets = [{"status": "failed", "reason": secrets_payload}]

                logger.info("Processed %d agent secrets for federated_tenant_id=%s.", len(processed_secrets), federated_tenant_id)

            catalogs_stored = sum(1 for p in processed_assets["catalogs"] if p["status"] == "stored")
            catalogs_updated = sum(1 for p in processed_assets["catalogs"] if p["status"] == "updated")
            catalogs_failed = sum(1 for p in processed_assets["catalogs"] if p["status"] == "failed")

            subcatalogs_stored = sum(1 for p in processed_assets["subcatalogs"] if p["status"] == "stored")
            subcatalogs_updated = sum(1 for p in processed_assets["subcatalogs"] if p["status"] == "updated")
            subcatalogs_failed = sum(1 for p in processed_assets["subcatalogs"] if p["status"] == "failed")

            agents_stored = sum(1 for p in processed_assets["agents"] if p["status"] == "stored")
            agents_updated = sum(1 for p in processed_assets["agents"] if p["status"] == "updated")
            agents_failed = sum(1 for p in processed_assets["agents"] if p["status"] == "failed")

            federated_auths_stored = sum(1 for p in processed_assets["agent_authentications"] if p["status"] == "stored")
            federated_auths_updated = sum(1 for p in processed_assets["agent_authentications"] if p["status"] == "updated")
            federated_auths_failed = sum(1 for p in processed_assets["agent_authentications"] if p["status"] == "failed")

            manifests_stored = sum(1 for p in processed_manifests if p["status"] == "stored")
            manifests_failed = sum(1 for p in processed_manifests if p["status"] == "failed")
            manifests_skipped = sum(1 for p in processed_manifests if p["status"] == "skipped")

            embeddings_stored = sum(1 for p in processed_manifests if p.get("embedding_status") == "stored")
            embeddings_failed = sum(1 for p in processed_manifests if p.get("embedding_status") == "failed")
            embeddings_skipped = sum(1 for p in processed_manifests if p.get("embedding_status") == "skipped")

            secrets_stored = sum(1 for p in processed_secrets if p["status"] == "stored")
            secrets_updated = sum(1 for p in processed_secrets if p["status"] == "updated")
            secrets_failed = sum(1 for p in processed_secrets if p["status"] == "failed")
            secrets_skipped = sum(1 for p in processed_secrets if p["status"] == "skipped")

            status_message = (
                f"Catalogs: {catalogs_stored} stored, {catalogs_updated} updated, {catalogs_failed} failed. "
                f"Subcatalogs: {subcatalogs_stored} stored, {subcatalogs_updated} updated, {subcatalogs_failed} failed. "
                f"Agents: {agents_stored} stored, {agents_updated} updated, {agents_failed} failed. "
                f"Federated agent authentications: {federated_auths_stored} stored, {federated_auths_updated} updated, "
                f"{federated_auths_failed} failed. "
                f"Manifests: {manifests_stored} stored, {manifests_failed} failed, {manifests_skipped} skipped. "
                f"Manifest embeddings: {embeddings_stored} stored, {embeddings_failed} failed, {embeddings_skipped} skipped. "
                f"Agent secrets: {secrets_stored} stored, {secrets_updated} updated, {secrets_failed} failed, "
                f"{secrets_skipped} skipped."
            )
            logger.info("fetchAndInsertTenantAgentsData completed for federated_tenant_id=%s: %s", federated_tenant_id, status_message)

            return FetchAndInsertTenantAgentsDataOutputSchema(
                status_code=200,
                status_message=status_message,
                is_error=tool_result.is_error,
                data={
                    "manifests": processed_manifests,
                    "agent_secrets": processed_secrets,
                    "federated_assets": {
                        "catalogs": processed_assets["catalogs"],
                        "subcatalogs": processed_assets["subcatalogs"],
                        "agents": processed_assets["agents"],
                        "agent_authentications": processed_assets["agent_authentications"],
                    },
                },
                content=tool_result.content,
            )

        except ReauthRequiredError as exc:
            logger.warning("fetchAndInsertTenantAgentsData re-authentication required for federated_tenant_id=%s: %s", federated_tenant_id, exc)
            return FetchAndInsertTenantAgentsDataOutputSchema(
                status_code=401,
                status_message=f"Re-authentication required: {str(exc)}",
                is_error=True,
                data=None,
                content=[],
            )
        except Exception as exc:
            logger.error("fetchAndInsertTenantAgentsData failed for federated_tenant_id=%s: %s", federated_tenant_id, exc, exc_info=True)
            return FetchAndInsertTenantAgentsDataOutputSchema(
                status_code=500,
                status_message=str(exc),
                is_error=True,
                data=None,
                content=[],
            )
