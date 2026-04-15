from typing import Any, Dict, List

CATALOG_ID_FIELDS = {"catalog_id"}
CATALOG_DATA_ID_FIELDS = {"catalog_data_id"}
DEPARTMENT_ID_FIELDS = {"department_id"}
AGENT_ID_FIELDS = {"agent_id", "asset_id"}
ASSET_TYPE_ID_FIELDS = {"asset_type_id"}
DEFAULT_VALIDATION_ID_FIELDS = {"default_validation_id"}

ALLOWED_AGENT_COLUMNS = {
    "agent_type",
    "contribution_id",
    "name",
    "description",
    "audience",
    "version",
    "capabilities",
    "domain_ids",
    "department_id",
    "repo_url",
    "ecr_url",
    "branch",
    "agent_endpoint",
    "validation_status",
    "is_publish",
    "is_active",
    "a2a_compliant",
    "mcp_compliant",
    "time_saved_per_exec",
    "cost_per_exec",
    "est_roi",
    "est_time_per_month",
    "est_net_val_per_month",
    "created_by",
    "runtime",
    "deployed",
    "has_ui",
    "agentasmcp",
    "catalog_id",
    "catalog_data_id",
    "usage",
    "integration",
    "merge_ref",
    "industry_type_id",
    "is_global",
    "agent_protocol",
    "is_dependent",
    "dependent_asset_id",
    "is_standalone",
    "provider",
    "is_a2a",
}

def strip_fields(item: Dict[str, Any], fields_to_remove: set) -> Dict[str, Any]:
    return {k: v for k, v in item.items() if k not in fields_to_remove}

def normalize_to_list(value: Any) -> List[Dict[str, Any]]:
    if not value:
        return []
    if isinstance(value, dict):
        return [value]
    return [item for item in value if isinstance(item, dict)]

def remap_ids(value: Any, id_map: Dict[Any, int]) -> Any:
    if isinstance(value, list):
        return [id_map.get(item, item) for item in value]
    if value is None:
        return None
    return id_map.get(value, value)


async def bulk_insert_catalog_data_agents(pool, payload: Dict[str, Any]) -> Dict[str, Any]:
    catalog_items = normalize_to_list(payload.get("catalog"))
    print(f"Catalog Items: {catalog_items}")
    catalog_data_items = normalize_to_list(payload.get("catalog_data"))
    print(f"Catalog Data Items: {catalog_data_items}")
    department_items = normalize_to_list(payload.get("department_data") or payload.get("departments"))
    print(f"Department Items: {department_items}")
    asset_type_items = normalize_to_list(payload.get("asset_types"))
    print(f"Asset Type Items: {asset_type_items}")
    default_validation_items = normalize_to_list(payload.get("default_validations"))
    print(f"Default Validation Items: {default_validation_items}")
    agent_items = normalize_to_list(payload.get("agents_data"))
    print(f"Agent Items: {agent_items}")

    catalog_id_map: Dict[Any, int] = {}
    catalog_data_id_map: Dict[Any, int] = {}
    department_id_map: Dict[Any, int] = {}
    inserted_catalog_ids: List[int] = []
    inserted_catalog_data_ids: List[int] = []
    inserted_department_ids: List[int] = []
    inserted_asset_type_ids: List[int] = []
    inserted_default_validation_ids: List[int] = []
    inserted_agent_ids: List[int] = []
    skipped_agents_invalid_department: List[Dict[str, Any]] = []

    async with pool.acquire() as conn:
        async with conn.transaction():
            # 1) Insert into neump.catalog — strip CATALOG_ID_FIELDS
            for item in catalog_items:
                old_catalog_id = item.get("catalog_id")
                row = strip_fields(item, CATALOG_ID_FIELDS)
                print(row)
                new_catalog_id = await conn.fetchval(
                    """
                    INSERT INTO neump.catalog (catalog_name, catalog_description, is_active)
                    VALUES ($1, $2, $3)
                    RETURNING catalog_id
                    """,
                    row.get("catalog_name"),
                    row.get("catalog_description"),
                    row.get("is_active", True),
                )
                inserted_catalog_ids.append(new_catalog_id)
                if old_catalog_id is not None:
                    catalog_id_map[old_catalog_id] = new_catalog_id

            # 2) Insert into neump.catalog_data — strip CATALOG_DATA_ID_FIELDS, remap catalog_id
            for item in catalog_data_items:
                old_catalog_data_id = item.get("catalog_data_id")
                row = strip_fields(item, CATALOG_DATA_ID_FIELDS)
                print(row,"catalog data row")
                mapped_catalog_id = remap_ids(row.get("catalog_id"), catalog_id_map)
                if not row.get("catalog_data_name") or mapped_catalog_id is None:
                    continue
                new_catalog_data_id = await conn.fetchval(
                    """
                    INSERT INTO neump.catalog_data (catalog_id, catalog_data_name, is_active, icon, display_order)
                    VALUES ($1, $2, $3, $4, $5)
                    RETURNING catalog_data_id
                    """,
                    mapped_catalog_id,
                    row.get("catalog_data_name"),
                    row.get("is_active", True),
                    row.get("icon"),
                    row.get("display_order"),
                )
                inserted_catalog_data_ids.append(new_catalog_data_id)
                if old_catalog_data_id is not None:
                    catalog_data_id_map[old_catalog_data_id] = new_catalog_data_id

            # 3) Insert into neump.department from input payload
            for item in department_items:
                old_department_id = item.get("department_id")
                row = strip_fields(item, DEPARTMENT_ID_FIELDS)
                department_name = row.get("department_name")
                if not department_name:
                    continue

                new_department_id = await conn.fetchval(
                    """
                    INSERT INTO neump.department (department_name, description, is_active)
                    VALUES ($1, $2, $3)
                    RETURNING department_id
                    """,
                    department_name,
                    row.get("description"),
                    row.get("is_active", True),
                )

                inserted_department_ids.append(new_department_id)
                if old_department_id is not None:
                    department_id_map[old_department_id] = new_department_id

            # 4) Insert into neump.asset_type — skip if asset_type_name already exists
            for item in asset_type_items:
                row = strip_fields(item, ASSET_TYPE_ID_FIELDS)
                asset_type_name = row.get("asset_type_name")
                if not asset_type_name:
                    continue
                print(row, "asset_type row")
                existing_id = await conn.fetchval(
                    "SELECT asset_type_id FROM neump.asset_type WHERE LOWER(asset_type_name) = LOWER($1) LIMIT 1",
                    asset_type_name,
                )
                if not existing_id:
                    new_asset_type_id = await conn.fetchval(
                        """
                        INSERT INTO neump.asset_type
                            (asset_type_name, description, is_active, image, reference_table_name, label)
                        VALUES ($1, $2, $3, $4, $5, $6)
                        RETURNING asset_type_id
                        """,
                        asset_type_name,
                        row.get("description"),
                        row.get("is_active", True),
                        row.get("image"),
                        row.get("reference_table_name"),
                        row.get("label"),
                    )
                    inserted_asset_type_ids.append(new_asset_type_id)

            # 5) Insert into neump.default_department_validations — skip if validation_name already exists
            for item in default_validation_items:
                row = strip_fields(item, DEFAULT_VALIDATION_ID_FIELDS)
                validation_name = row.get("validation_name")
                if not validation_name:
                    continue
                print(row, "default_validation row")
                existing_id = await conn.fetchval(
                    """
                    SELECT default_validation_id FROM neump.default_department_validations
                    WHERE LOWER(validation_name) = LOWER($1)
                    LIMIT 1
                    """,
                    validation_name,
                )
                if not existing_id:
                    new_default_validation_id = await conn.fetchval(
                        """
                        INSERT INTO neump.default_department_validations
                            (validation_name, description, fix_suggestion, category, is_active,
                             is_mandatory, url, audience, asset_type, severity, contribution_type, validation_type)
                        VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12)
                        RETURNING default_validation_id
                        """,
                        validation_name,
                        row.get("description"),
                        row.get("fix_suggestion"),
                        row.get("category"),
                        row.get("is_active", True),
                        row.get("is_mandatory", False),
                        row.get("url"),
                        row.get("audience"),
                        row.get("asset_type"),
                        row.get("severity"),
                        row.get("contribution_type"),
                        row.get("validation_type"),
                    )
                    inserted_default_validation_ids.append(new_default_validation_id)

            # 6) Insert into neump.agent — strip AGENT_ID_FIELDS, remap catalog_id/catalog_data_id/department_id
            for item in agent_items:
                print("********************************************")
                print(f"Processing agent item: {item}")
                row = strip_fields(item, AGENT_ID_FIELDS)
                row["catalog_id"] = remap_ids(row.get("catalog_id"), catalog_id_map)
                row["catalog_data_id"] = remap_ids(row.get("catalog_data_id"), catalog_data_id_map)

                raw_department_id = row.get("department_id")
                print(f"Raw department ID: {raw_department_id}")

                mapped_department_id = None
                if raw_department_id is not None:
                    mapped_department_id = remap_ids(raw_department_id, department_id_map)
                    if mapped_department_id == raw_department_id:
                        mapped_department_id = None

                if raw_department_id is not None and mapped_department_id is None:
                    skipped_agents_invalid_department.append(
                        {
                            "name": row.get("name"),
                            "invalid_department_id": raw_department_id,
                        }
                    )
                    continue

                row["department_id"] = mapped_department_id

                row = {k: v for k, v in row.items() if k in ALLOWED_AGENT_COLUMNS}
                if not row.get("name"):
                    continue
                print(row,"agent row after remapping and stripping")
                columns = list(row.keys())
                values = [row[c] for c in columns]
                placeholders = ", ".join(f"${i}" for i in range(1, len(values) + 1))
                print(row,"agent row")
                print(f"Columns: {columns}")
                print(f"Placeholders: {placeholders}")
                print(f"Values: {values}")
                new_agent_id = await conn.fetchval(
                    f"""
                    INSERT INTO neump.agent ({", ".join(columns)})
                    VALUES ({placeholders})
                    RETURNING agent_id
                    """,
                    *values,
                )
                inserted_agent_ids.append(new_agent_id)

    return {
        "catalog_inserted_count": len(inserted_catalog_ids),
        "catalog_data_inserted_count": len(inserted_catalog_data_ids),
        "department_inserted_count": len(inserted_department_ids),
        "asset_type_inserted_count": len(inserted_asset_type_ids),
        "default_validation_inserted_count": len(inserted_default_validation_ids),
        "agents_inserted_count": len(inserted_agent_ids),
        "agents_skipped_invalid_department_count": len(skipped_agents_invalid_department),
        "agents_skipped_invalid_department": skipped_agents_invalid_department,
        "catalog_ids": inserted_catalog_ids,
        "catalog_data_ids": inserted_catalog_data_ids,
        "department_ids": inserted_department_ids,
        "asset_type_ids": inserted_asset_type_ids,
        "default_validation_ids": inserted_default_validation_ids,
        "agent_ids": inserted_agent_ids,
    }
