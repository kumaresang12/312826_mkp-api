import ast
import json
import os
from typing import Any
from uuid import UUID, uuid4

from connector.database.postgresConnector import DBConnectionError, get_db_pool
from schemas.graphql.syncMcpDataSchema import SyncMcpDataItem
from services.contributeService import upload_to_object_store
from services.createAgentEmbeddingsService import create_agent_embeddings
from services.mcpClient.commonmcpClient import call_mcp_tool
from services.secretStore.secretStoreClient import create_secret_in_store


def _parse_mcp_result(result: Any) -> Any:
    if isinstance(result, dict):
        return result

    if isinstance(result, list):
        if len(result) == 1 and isinstance(result[0], dict) and "text" in result[0]:
            text_value = result[0].get("text")
            if isinstance(text_value, str):
                return _parse_json_like(text_value)
        return result

    content = getattr(result, "content", None)
    if isinstance(content, list) and content:
        first = content[0]
        text_value = first.get("text") if isinstance(first, dict) else getattr(first, "text", None)
        if isinstance(text_value, str):
            return _parse_json_like(text_value)

    data = getattr(result, "data", None)
    if data is not None:
        return data

    text = str(result)
    return _parse_json_like(text)


def _parse_json_like(value: Any) -> Any:
    if not isinstance(value, str):
        return value

    text = value.strip()
    if not text:
        return ""

    try:
        return json.loads(text)
    except Exception:
        return value


def _extract_list_payload(payload: Any) -> list[dict]:
    parsed = _parse_json_like(payload)

    if isinstance(parsed, list):
        return [item for item in parsed if isinstance(item, dict)]

    if isinstance(parsed, dict):
        for key in ("data", "result", "items", "mcps", "catalogs", "catalog"):
            value = parsed.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]

    return []


async def _call_remote_tool(
    user_id: str,
    server_url: str,
    tool_name: str,
    catalog_id: list[int] | None,
    include_catalog_filter: bool = True,
) -> list[dict]:
    arguments = {"catalog_id": catalog_id} if include_catalog_filter else {}

    result = await call_mcp_tool(
        user_id=user_id,
        server_url=server_url,
        tool_name=tool_name,
        arguments=arguments,
    )

    print(f"[DEBUG] tool={tool_name} raw_result={result}")
    parsed = _extract_list_payload(_parse_mcp_result(result))
    print(f"[DEBUG] tool={tool_name} parsed_rows={parsed}")
    return parsed


def _normalize_int_list(value: Any) -> list[int]:
    if not isinstance(value, list):
        return []

    normalized: list[int] = []
    for item in value:
        try:
            normalized.append(int(item))
        except (TypeError, ValueError):
            continue

    return normalized


def _normalize_name(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    return value.strip().lower()


def _is_deployed_mcp(mcp_row: dict) -> bool:
    mcp_type = mcp_row.get("type")
    if not isinstance(mcp_type, str):
        return False
    return mcp_type.strip().lower() == "deployed"


def _extract_name_list(value: Any) -> list[str]:
    if isinstance(value, str):
        name = value.strip()
        return [name] if name else []

    if isinstance(value, list):
        names: list[str] = []
        for item in value:
            if isinstance(item, str):
                stripped = item.strip()
                if stripped:
                    names.append(stripped)
            elif isinstance(item, dict):
                for key in ("catalog_name", "catalog_data_name", "name"):
                    candidate = item.get(key)
                    if isinstance(candidate, str) and candidate.strip():
                        names.append(candidate.strip())
                        break
        return names

    return []


def _extract_remote_catalog_maps(payload: Any) -> tuple[dict[int, str], dict[int, tuple[str, str]]]:
    parsed = _parse_json_like(payload)

    roots: list[dict] = []
    if isinstance(parsed, list):
        roots.extend([item for item in parsed if isinstance(item, dict)])
    elif isinstance(parsed, dict):
        for key in ("data", "result", "items", "catalogs", "catalog"):
            value = parsed.get(key)
            if isinstance(value, list):
                roots.extend([item for item in value if isinstance(item, dict)])

    catalog_name_by_id: dict[int, str] = {}
    catalog_data_meta_by_id: dict[int, tuple[str, str]] = {}

    for item in roots:
        catalog_id_raw = item.get("catalog_id", item.get("id"))
        catalog_name = (item.get("catalog_name") or item.get("name") or "").strip()

        try:
            catalog_id = int(catalog_id_raw)
        except (TypeError, ValueError):
            catalog_id = None

        if catalog_id is not None and catalog_name:
            catalog_name_by_id[catalog_id] = catalog_name

        catalog_items = item.get("catalog_items")
        if not isinstance(catalog_items, list):
            catalog_items = item.get("catalog_data") if isinstance(item.get("catalog_data"), list) else []
        if not isinstance(catalog_items, list):
            catalog_items = item.get("subcatalogs") if isinstance(item.get("subcatalogs"), list) else []

        for data_item in catalog_items:
            if not isinstance(data_item, dict):
                continue

            catalog_data_id_raw = data_item.get("catalog_data_id", data_item.get("id"))
            catalog_data_name = (data_item.get("catalog_data_name") or data_item.get("name") or "").strip()
            if not catalog_data_name:
                continue

            try:
                catalog_data_id = int(catalog_data_id_raw)
            except (TypeError, ValueError):
                continue

            if catalog_name:
                catalog_data_meta_by_id[catalog_data_id] = (catalog_name, catalog_data_name)

    return catalog_name_by_id, catalog_data_meta_by_id


async def _load_local_catalog_maps(
    connection,
    federated_tenant_id: int,
) -> tuple[dict[str, int], dict[tuple[str, str], int], dict[str, list[int]]]:
    catalog_name_to_id: dict[str, int] = {}
    catalog_rows = await connection.fetch(
        """
        SELECT catalog_id, catalog_name
        FROM neump.catalog
        WHERE federated_tenant_id = $1
        ORDER BY catalog_id DESC
        """,
        federated_tenant_id,
    )
    for row in catalog_rows:
        key = _normalize_name(row.get("catalog_name"))
        if key and key not in catalog_name_to_id:
            catalog_name_to_id[key] = int(row["catalog_id"])

    catalog_data_pair_to_id: dict[tuple[str, str], int] = {}
    catalog_data_name_to_ids: dict[str, list[int]] = {}
    catalog_data_rows = await connection.fetch(
        """
        SELECT
            cd.catalog_data_id,
            cd.catalog_data_name,
            c.catalog_name
        FROM neump.catalog_data cd
        JOIN neump.catalog c ON c.catalog_id = cd.catalog_id
        WHERE cd.federated_tenant_id = $1
          AND c.federated_tenant_id = $1
        ORDER BY cd.catalog_data_id DESC
        """,
        federated_tenant_id,
    )

    for row in catalog_data_rows:
        data_name_key = _normalize_name(row.get("catalog_data_name"))
        catalog_name_key = _normalize_name(row.get("catalog_name"))
        if not data_name_key:
            continue

        pair_key = (catalog_name_key, data_name_key)
        if catalog_name_key and pair_key not in catalog_data_pair_to_id:
            catalog_data_pair_to_id[pair_key] = int(row["catalog_data_id"])

        if data_name_key not in catalog_data_name_to_ids:
            catalog_data_name_to_ids[data_name_key] = []

        data_id = int(row["catalog_data_id"])
        if data_id not in catalog_data_name_to_ids[data_name_key]:
            catalog_data_name_to_ids[data_name_key].append(data_id)

    return catalog_name_to_id, catalog_data_pair_to_id, catalog_data_name_to_ids


def _map_catalog_ids_for_mcp(
    mcp_row: dict,
    source_catalog_name_by_id: dict[int, str],
    source_catalog_data_meta_by_id: dict[int, tuple[str, str]],
    local_catalog_name_to_id: dict[str, int],
    local_catalog_data_pair_to_id: dict[tuple[str, str], int],
    local_catalog_data_name_to_ids: dict[str, list[int]],
) -> tuple[list[int], list[int]]:
    source_catalog_ids = _normalize_int_list(mcp_row.get("catalog"))
    source_catalog_data_ids = _normalize_int_list(mcp_row.get("catalog_data"))

    catalog_name_candidates = set(_extract_name_list(mcp_row.get("catalog_name")))
    catalog_name_candidates.update(_extract_name_list(mcp_row.get("catalog_names")))
    for source_catalog_id in source_catalog_ids:
        source_catalog_name = source_catalog_name_by_id.get(source_catalog_id)
        if source_catalog_name:
            catalog_name_candidates.add(source_catalog_name)

    mapped_catalog_ids: list[int] = []
    for catalog_name in catalog_name_candidates:
        target_catalog_id = local_catalog_name_to_id.get(_normalize_name(catalog_name))
        if target_catalog_id and target_catalog_id not in mapped_catalog_ids:
            mapped_catalog_ids.append(target_catalog_id)

    catalog_data_name_candidates = set(_extract_name_list(mcp_row.get("catalog_data_name")))
    catalog_data_name_candidates.update(_extract_name_list(mcp_row.get("catalog_data_names")))
    catalog_data_pair_candidates: set[tuple[str, str]] = set()

    for source_catalog_data_id in source_catalog_data_ids:
        source_meta = source_catalog_data_meta_by_id.get(source_catalog_data_id)
        if not source_meta:
            continue

        source_catalog_name, source_catalog_data_name = source_meta
        if source_catalog_name and source_catalog_data_name:
            catalog_data_pair_candidates.add((
                _normalize_name(source_catalog_name),
                _normalize_name(source_catalog_data_name),
            ))
            catalog_data_name_candidates.add(source_catalog_data_name)

    mapped_catalog_data_ids: list[int] = []
    for pair_key in catalog_data_pair_candidates:
        target_catalog_data_id = local_catalog_data_pair_to_id.get(pair_key)
        if target_catalog_data_id and target_catalog_data_id not in mapped_catalog_data_ids:
            mapped_catalog_data_ids.append(target_catalog_data_id)

    for catalog_data_name in catalog_data_name_candidates:
        name_key = _normalize_name(catalog_data_name)
        if not name_key:
            continue
        target_ids = local_catalog_data_name_to_ids.get(name_key, [])
        for target_id in target_ids:
            if target_id not in mapped_catalog_data_ids:
                mapped_catalog_data_ids.append(target_id)

    return mapped_catalog_ids, mapped_catalog_data_ids


def _normalize_uuid(value: Any) -> UUID:
    if isinstance(value, UUID):
        return value

    if isinstance(value, str):
        try:
            return UUID(value)
        except ValueError:
            pass

    return uuid4()


def _normalize_usage_json(value: Any) -> str | None:
    if value is None:
        return None

    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return None
        try:
            parsed = json.loads(stripped)
            return json.dumps(parsed)
        except Exception:
            return json.dumps({"value": stripped})

    try:
        return json.dumps(value)
    except Exception:
        return None


def _normalize_secret_values(secret_values: Any) -> dict:
    if isinstance(secret_values, str):
        try:
            secret_values = json.loads(secret_values)
        except Exception:
            try:
                secret_values = ast.literal_eval(secret_values)
            except Exception:
                secret_values = {}

    if not isinstance(secret_values, dict):
        return {}

    normalized = {}
    for key, value in secret_values.items():
        if isinstance(value, str):
            stripped = value.strip()
            parsed_value: Any = stripped
            if stripped:
                try:
                    parsed_value = json.loads(stripped)
                except Exception:
                    try:
                        parsed_value = ast.literal_eval(stripped)
                    except Exception:
                        parsed_value = stripped
            normalized[key] = parsed_value
        else:
            normalized[key] = value

    return normalized


async def _resolve_catalog_context(
    connection,
    federated_tenant_id: int | None,
    catalog_id: list[int] | None,
) -> tuple[list[int] | None, list[int] | None]:
    if federated_tenant_id is None or not catalog_id:
        return None, None

    try:
        catalogs = await connection.fetch(
            """
            SELECT catalog_id
            FROM neump.catalog
            WHERE federated_tenant_id = $1
              AND catalog_id = ANY($2::int[])
            """,
            federated_tenant_id,
            catalog_id,
        )

        resolved_catalogs = [int(row["catalog_id"]) for row in catalogs]

        if not resolved_catalogs:
            return None, None

        catalog_data = await connection.fetch(
            """
            SELECT catalog_data_id
            FROM neump.catalog_data
            WHERE federated_tenant_id = $1
              AND catalog_id = ANY($2::int[])
            """,
            federated_tenant_id,
            resolved_catalogs,
        )

        resolved_catalog_data = [int(row["catalog_data_id"]) for row in catalog_data]
        return resolved_catalogs, resolved_catalog_data

    except Exception:
        return None, None


async def _insert_mcp(
    connection,
    mcp_row: dict,
    default_catalog: list[int] | None,
    default_catalog_data: list[int] | None,
    federated_tenant_id: int | None = None,
) -> tuple[dict, bool]:
    name = (mcp_row.get("name") or "").strip()
    if not name:
        raise ValueError("MCP name is required")

    catalog = default_catalog if default_catalog is not None else _normalize_int_list(mcp_row.get("catalog"))
    catalog_data = (
        default_catalog_data
        if default_catalog_data is not None
        else _normalize_int_list(mcp_row.get("catalog_data"))
    )

    usage_json = _normalize_usage_json(mcp_row.get("usage"))

    department = mcp_row.get("department")
    try:
        department = int(department) if department is not None else None
    except (TypeError, ValueError):
        department = None

    if department is None:
        raise ValueError(f"department is required for MCP '{name}'")

    created = await connection.fetchrow(
        """
        SELECT id, contribution_id, asset_id, created_at
        FROM neump.create_mcp(
            p_name => $1,
            p_type => $2,
            p_version => $3,
            p_publisher => $4,
            p_department => $5,
            p_description => $6,
            p_license => $7,
            p_domain => $8,
            p_capabilities => $9,
            p_integrations => $10,
            p_catalog => $11,
            p_catalog_data => $12,
            p_runtime => $13,
            p_published => $14,
            p_active => $15,
            p_status => $16,
            p_deployed => $17,
            p_usage => $18::jsonb,
            p_contribution_id => $19::uuid,
            p_merge_ref => $20,
            p_updated_by => $21,
            p_federated_tenant_id => $22
        )
        """,
        name,
        (mcp_row.get("type") or "deployed"),
        (mcp_row.get("version") or "1.0.0"),
        (mcp_row.get("publisher") or mcp_row.get("updated_by") or "system"),
        department,
        mcp_row.get("description"),
        mcp_row.get("license"),
        _normalize_int_list(mcp_row.get("domain")),
        mcp_row.get("capabilities") if isinstance(mcp_row.get("capabilities"), list) else [],
        mcp_row.get("integrations") if isinstance(mcp_row.get("integrations"), list) else [],
        catalog,
        catalog_data,
        mcp_row.get("runtime"),
        bool(mcp_row.get("published", True)),
        bool(mcp_row.get("active", True)),
        mcp_row.get("status") or "approved",
        bool(mcp_row.get("deployed", True)),
        usage_json,
        _normalize_uuid(mcp_row.get("contribution_id")),
        mcp_row.get("merge_ref") or "",
        mcp_row.get("updated_by") or mcp_row.get("publisher") or "system",
        federated_tenant_id,
    )

    if not created:
        raise RuntimeError(f"Unable to create MCP '{name}'")

    return dict(created), True


async def sync_mcp_data_service(
    federated_tenant_id: int | None,
    catalog_id: list[int] | None,
    server_url: str,
    user_id: str,
) -> dict:
    normalized_catalog_ids = _normalize_int_list(catalog_id)
    catalog_ids_for_remote = normalized_catalog_ids if normalized_catalog_ids else None

    print(f"[DEBUG] catalog_ids_for_remote={catalog_ids_for_remote}")
    catalog_rows = await _call_remote_tool(
        user_id=user_id,
        server_url=server_url,
        tool_name="get_mcp_catalog_data",
        catalog_id=catalog_ids_for_remote,
    )
    print(f"[DEBUG] catalog_rows count={len(catalog_rows)}, data={catalog_rows}")

    deployed_catalog_rows = [row for row in catalog_rows if _is_deployed_mcp(row)]
    print(
        "[DEBUG] deployed_catalog_rows count="
        f"{len(deployed_catalog_rows)} skipped_non_deployed={len(catalog_rows) - len(deployed_catalog_rows)}"
    )

    source_catalog_rows = await _call_remote_tool(
        user_id=user_id,
        server_url=server_url,
        tool_name="get_federated_tenant_asset_count",
        catalog_id=None,
        include_catalog_filter=False,
    )

    source_catalog_name_by_id, source_catalog_data_meta_by_id = _extract_remote_catalog_maps(
        source_catalog_rows
    )

    db_pool = await get_db_pool()
    if isinstance(db_pool, DBConnectionError):
        raise RuntimeError(str(db_pool.error))

    mcp_records_by_name: dict[str, dict] = {}
    mcp_records_by_contribution: dict[str, dict] = {}
    sync_state_by_name: dict[str, dict] = {}

    async with db_pool.acquire() as connection:
        resolved_catalog, resolved_catalog_data = await _resolve_catalog_context(
            connection,
            federated_tenant_id,
            catalog_ids_for_remote,
        )

        local_catalog_name_to_id: dict[str, int] = {}
        local_catalog_data_pair_to_id: dict[tuple[str, str], int] = {}
        local_catalog_data_name_to_ids: dict[str, list[int]] = {}
        if federated_tenant_id is not None:
            (
                local_catalog_name_to_id,
                local_catalog_data_pair_to_id,
                local_catalog_data_name_to_ids,
            ) = await _load_local_catalog_maps(connection, federated_tenant_id)

        async with connection.transaction():
            for row in deployed_catalog_rows:
                name = (row.get("name") or "").strip()
                if not name:
                    continue

                target_catalog = resolved_catalog
                target_catalog_data = resolved_catalog_data

                if federated_tenant_id is not None:
                    (
                        target_catalog,
                        target_catalog_data,
                    ) = _map_catalog_ids_for_mcp(
                        mcp_row=row,
                        source_catalog_name_by_id=source_catalog_name_by_id,
                        source_catalog_data_meta_by_id=source_catalog_data_meta_by_id,
                        local_catalog_name_to_id=local_catalog_name_to_id,
                        local_catalog_data_pair_to_id=local_catalog_data_pair_to_id,
                        local_catalog_data_name_to_ids=local_catalog_data_name_to_ids,
                    )

                created_row, inserted = await _insert_mcp(
                    connection=connection,
                    mcp_row=row,
                    default_catalog=target_catalog,
                    default_catalog_data=target_catalog_data,
                    federated_tenant_id=federated_tenant_id,
                )

                contribution_id = str(created_row.get("contribution_id") or row.get("contribution_id") or "")
                record = {
                    "id": created_row.get("id"),
                    "name": name,
                    "contribution_id": contribution_id,
                    "asset_id": row.get("asset_id") or created_row.get("asset_id"),
                }

                mcp_records_by_name[name.lower()] = record
                if contribution_id:
                    mcp_records_by_contribution[contribution_id] = record

                sync_state_by_name[name] = {
                    "mcp_name": name,
                    "contribution_id": contribution_id,
                    "catalog_synced": True,
                    "wiki_synced": False,
                    "secret_synced": False,
                    "manifest_synced": False,
                    "details": {
                        "inserted": inserted,
                        "embedding_created": False,
                    },
                }

    wiki_rows = await _call_remote_tool(
        user_id=user_id,
        server_url=server_url,
        tool_name="get_mcp_wiki",
        catalog_id=catalog_ids_for_remote,
    )

    for wiki_row in wiki_rows:
        mcp_name = (wiki_row.get("mcpname") or "").strip()
        contribution_id = str(wiki_row.get("contributionid") or "")

        if (
            _normalize_name(mcp_name) not in mcp_records_by_name
            and contribution_id not in mcp_records_by_contribution
        ):
            continue

        wiki_content = wiki_row.get("wiki") or ""
        if not mcp_name or not str(wiki_content).strip():
            continue

        if not contribution_id:
            mapped = mcp_records_by_name.get(mcp_name.lower())
            contribution_id = str(mapped.get("contribution_id")) if mapped else ""

        if not contribution_id:
            continue

        await upload_to_object_store(
            content=wiki_content,
            file_name="wiki.txt",
            file_path=f"contribution/mcp/{contribution_id}/policies/documentation/wiki.txt",
            content_type="text/plain",
        )

        if mcp_name in sync_state_by_name:
            sync_state_by_name[mcp_name]["wiki_synced"] = True

    secret_rows = await _call_remote_tool(
        user_id=user_id,
        server_url=server_url,
        tool_name="get_mcp_secrets",
        catalog_id=catalog_ids_for_remote,
    )

    secret_ref_by_contribution: dict[str, str] = {}
    secret_ref_by_mcp_name: dict[str, str] = {}

    async with db_pool.acquire() as connection:
        for secret_row in secret_rows:
            mcp_name = (secret_row.get("mcpname") or "").strip()
            contribution_id = str(secret_row.get("contributionid") or "")

            if (
                _normalize_name(mcp_name) not in mcp_records_by_name
                and contribution_id not in mcp_records_by_contribution
            ):
                continue

            secret_name = (secret_row.get("secretname") or "").strip()
            secret_values = secret_row.get("secretvalues")

            if not secret_name or not secret_values:
                continue

            mcp_id = None
            if federated_tenant_id is not None:
                try:
                    mcp_id = await connection.fetchval(
                        """
                        SELECT id
                        FROM neump.mcp
                        WHERE LOWER(name) = LOWER($1)
                          AND federated_tenant_id = $2
                        ORDER BY id DESC
                        LIMIT 1
                        """,
                        mcp_name,
                        federated_tenant_id,
                    )
                except Exception:
                    mcp_id = None

            if mcp_id is None:
                mcp_id = await connection.fetchval(
                    """
                    SELECT id
                    FROM neump.mcp
                    WHERE LOWER(name) = LOWER($1)
                    ORDER BY id DESC
                    LIMIT 1
                    """,
                    mcp_name,
                )

            if mcp_id is None:
                continue

            target_secret_name = f"riaimkp/{os.getenv('ENVIRONMENT')}/mcp/authentication/{mcp_id}"
            normalized_secret_values = _normalize_secret_values(secret_values)
            if not normalized_secret_values:
                continue

            await create_secret_in_store(target_secret_name, normalized_secret_values)

            if not contribution_id:
                mapped = mcp_records_by_name.get(mcp_name.lower())
                contribution_id = str(mapped.get("contribution_id")) if mapped else ""

            if contribution_id:
                secret_ref_by_contribution[contribution_id] = target_secret_name

            if mcp_name:
                secret_ref_by_mcp_name[mcp_name.lower()] = target_secret_name
                if mcp_name in sync_state_by_name:
                    sync_state_by_name[mcp_name]["secret_synced"] = True

    manifest_rows = await _call_remote_tool(
        user_id=user_id,
        server_url=server_url,
        tool_name="get_mcp_manifests",
        catalog_id=catalog_ids_for_remote,
    )

    for manifest_row in manifest_rows:
        mcp_name = (manifest_row.get("mcpname") or manifest_row.get("mcname") or "").strip()
        contribution_id = str(manifest_row.get("contributionid") or "")

        if (
            _normalize_name(mcp_name) not in mcp_records_by_name
            and contribution_id not in mcp_records_by_contribution
        ):
            continue

        manifest_content = manifest_row.get("manifest")

        if isinstance(manifest_content, str):
            try:
                manifest_content = json.loads(manifest_content)
            except Exception:
                manifest_content = None

        if not mcp_name or not isinstance(manifest_content, dict):
            continue

        if not contribution_id:
            mapped = mcp_records_by_name.get(mcp_name.lower())
            contribution_id = str(mapped.get("contribution_id")) if mapped else ""

        if not contribution_id:
            continue

        new_secret_ref = (
            secret_ref_by_contribution.get(contribution_id)
            or secret_ref_by_mcp_name.get(mcp_name.lower())
        )

        if new_secret_ref:
            manifest_content.setdefault("mcp_connection", {})
            manifest_content["mcp_connection"]["secret_store_reference"] = new_secret_ref

        await upload_to_object_store(
            content=manifest_content,
            file_name="manifest.json",
            file_path=f"contribution/mcp/{contribution_id}/manifest/manifest.json",
            content_type="application/json",
        )

        mapped_mcp = mcp_records_by_name.get(mcp_name.lower())
        embedding_asset_id = mapped_mcp.get("asset_id") if mapped_mcp else None

        if embedding_asset_id:
            embedding_response = await create_agent_embeddings(
                {
                    "asset_id": embedding_asset_id,
                    "manifest": manifest_content,
                }
            )

            if embedding_response.get("status_code") == 1:
                raise RuntimeError(
                    embedding_response.get("status_message")
                    or f"Embedding creation failed for MCP '{mcp_name}'"
                )

            if mcp_name in sync_state_by_name:
                sync_state_by_name[mcp_name]["details"]["embedding_created"] = True

        if mcp_name in sync_state_by_name:
            sync_state_by_name[mcp_name]["manifest_synced"] = True

    mcps = [
        SyncMcpDataItem(
            mcpName=item["mcp_name"],
            contributionId=item["contribution_id"],
            catalogSynced=item["catalog_synced"],
            wikiSynced=item["wiki_synced"],
            secretSynced=item["secret_synced"],
            manifestSynced=item["manifest_synced"],
            details=item["details"],
        )
        for item in sync_state_by_name.values()
    ]

    return {
        "statusCode": 200,
        "statusMessage": "MCP sync completed successfully",
        "mcps": mcps,
    }
