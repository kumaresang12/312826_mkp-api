import base64
from uuid import UUID
from datetime import datetime, timezone
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchObjectStorageConfigSchema import ObjectStorageConfigModel
from langchain_mcp_adapters.client import MultiServerMCPClient
from fastmcp import Client
import json
import os
import re
from typing import Callable
from dotenv import load_dotenv
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR, REVIEWER
from services.encryption.encryptionData import decrypt_key

if os.path.exists(".env"):
    load_dotenv()

def _has_role_pattern(roles: list[str], pattern: str) -> bool:
    return any(isinstance(role, str) and re.search(re.escape(pattern), role) for role in roles)

async def create_agent(db_pool, **data):
    try:
        async with db_pool.acquire() as conn:
            existing = await conn.fetchval( "SELECT agent_id FROM neump.agent WHERE name = $1", data.get("name") )
            if existing:
                return False, None, "Agent already exists"
            
            agent_id = await conn.fetchval(
                """
                INSERT INTO neump.agent (
                    agent_type, contribution_id, name, description, audience, version, capabilities, domain_ids, department_id,
                    repo_url, branch, a2a_compliant, mcp_compliant,
                    time_saved_per_exec, cost_per_exec, est_roi, est_time_per_month, est_net_val_per_month, created_by, catalog_id, catalog_data_id,
                    usage, integration
                )
                VALUES (
                    $1,$2,$3,$4,$5,$6,$7,$8,$9,$10,
                    $11,$12,$13,$14,$15,$16,$17,$18,$19,$20,$21,$22,$23
                )
                RETURNING agent_id
                """,
                data.get("agent_type"), data.get("contribution_id"), data.get("name"), data.get("description"), data.get("audience"), data.get("version"), data.get("capabilities"), data.get("domain_ids"), data.get("department_id"),
                data.get("repo_url"), data.get("branch"), data.get("a2a_compliant", True), data.get("mcp_compliant", False),
                data.get("time_saved_per_exec", 0), data.get("cost_per_exec", 0), data.get("est_roi", 0), data.get("est_time_per_month", 0), data.get("est_net_val_per_month", 0), data.get("created_by"),
                data.get("catalog_id", []), data.get("catalog_data_id", []), data.get("usage"), data.get("integration")
            )
        return True, agent_id, None

    except Exception as e:
        return False, None, str(e)
    
async def get_validations_by_names(db_pool, validators: list, department_id: int):
    async with db_pool.acquire() as conn:
        rows = await conn.fetch("""
            SELECT
                validation_id,
                department_id,
                validation_name,
                description,
                fix_suggestion,
                category,
                is_active,
                is_mandatory,
                url,
                audience,
                asset_type,
                severity,
                contribution_type,
                validation_type
            FROM neump.validation
            WHERE validation_name = ANY($1) 
            AND department_id = $2 
            AND is_active = TRUE
            ORDER BY validation_id
        """, validators, department_id)
        return [dict(row) for row in rows]

async def insert_contribution_validations(db_pool, contribution_id: UUID, asset_type_id: int, compliance_checks: list[dict], created_by: str | None):
    """
    Insert one row per compliance check into contribution_validation table
    Returns list of inserted ids
    """
    check_ids = [a["validation_id"] for a in compliance_checks]
    check_names = [a["validation_name"] for a in compliance_checks]
    check_severity = [a["severity"] for a in compliance_checks]

    async with db_pool.acquire() as conn:
        rows = await conn.fetch(
            """
            INSERT INTO neump.contribution_validation (
                contribution_id,
                asset_type_id,
                validator_id,
                validator_name,
                validator_status,
                severity,
                created_at,
                created_by
            )
            SELECT $1::uuid, $2::int, check_id, check_name, 'not_started', severity, now(), $3::text
            FROM unnest( $4::int[], $5::text[], $6::text[] ) AS t(check_id, check_name, severity)
            RETURNING id;
            """,
            contribution_id,
            asset_type_id,
            created_by,
            check_ids,
            check_names,
            check_severity
        )

        return [row["id"] for row in rows]
    
async def update_validator_status( db_pool, validation_id: int, contribution_id: int, status: str ) -> str | None:
    """
    Update validator status for a given id and contribution_id.
    Returns created_by if row was updated, otherwise None.
    """
    async with db_pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            UPDATE neump.contribution_validation
            SET validator_status = $1
            WHERE id = $2 AND contribution_id = $3
            RETURNING created_by
            """,
            status,
            validation_id,
            contribution_id
        )

        if row:
            return (
                row,
                row["created_by"]
            )

        return None, None
    
async def are_all_validators_finished(db_pool, contribution_id: int) -> dict:
    """
    Checks whether all validators for a contribution have finished (none in_progress) and returns agent_id and contribution_status.
    """
    async with db_pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT
                NOT EXISTS (
                    SELECT 1
                    FROM neump.contribution_validation cv
                    WHERE cv.contribution_id = $1
                      AND cv.validator_status = 'in_progress'
                ) AS all_validators_finished,
                a.validation_status as contribution_status,
                a.agent_id AS agent_id,
                a.description AS description
            FROM neump.agent a
            WHERE a.contribution_id = $1
            LIMIT 1;
            """,
            contribution_id
        )

        if not row:
            return False, None, None, None

        return (
            row["all_validators_finished"],
            row["contribution_status"],
            row["agent_id"],
            row["description"]
        )
    
async def update_review_status( db_pool, agent_id: int, merge_ref: str ) -> bool:
    """
    Update contribution_status to 'in_review' for given agent_id.
    Returns True if updated, else False.
    """
    async with db_pool.acquire() as conn:
        result = await conn.execute(
            """
            UPDATE neump.agent
            SET validation_status = 'in_review',
                merge_ref = $1,
                updated_at = now()
            WHERE agent_id = $2
            """,
            merge_ref, agent_id
        )

        return result == "UPDATE 1"
    

async def update_approve_status( db_pool, agent_id: int, branch: str ) -> tuple[bool, str | None]:
    """
    Approve agent and return (success, contribution_id)
    """
    async with db_pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            UPDATE neump.agent
            SET validation_status = 'approved',
                branch = $1,
                merge_ref = '',
                updated_at = now()
            WHERE agent_id = $2
            RETURNING contribution_id
            """,
            branch,
            agent_id
        )

        if not row:
            return False, None

        return True, str(row["contribution_id"])
    
async def update_reject_status(db_pool, agent_id: int) -> bool:
    """
    Mark contribution as rejected for given agent_id.
    """
    async with db_pool.acquire() as conn:
        result = await conn.execute(
            """
            UPDATE neump.agent
            SET validation_status = 'rejected',
                is_publish = FALSE,
                merge_ref = '',
                updated_at = now()
            WHERE agent_id = $1
            """,
            agent_id
        )

        return result == "UPDATE 1"    

async def update_agent_status( db_pool, agent_id: int, status: str ) -> bool:
    """
    Update contribution_status for given agent_id.
    Returns True if updated, else False.
    """
    async with db_pool.acquire() as conn:
        result = await conn.execute(
            """
            UPDATE neump.agent
            SET validation_status = $1,
                updated_at = now()
            WHERE agent_id = $2
            """,
            status, agent_id
        )

        return result == "UPDATE 1"
    
async def fetch_validator_status_by_contribution(db_pool, contribution_id):
    """
    Fetch agent + validator status for a contribution_id.
    """

    query = """
        SELECT
            a.agent_id,
            a.name,
            a.branch,
            cv.id as validation_id,
            cv.validator_id,
            cv.validator_name,
            cv.validator_status,
            cv.updated_at
        FROM neump.agent a
        LEFT JOIN neump.contribution_validation cv
            ON a.contribution_id = cv.contribution_id
        WHERE a.contribution_id = $1
        ORDER BY cv.id;
    """

    async with db_pool.acquire() as conn:
        rows = await conn.fetch(query, contribution_id)

    return rows


async def fetch_combined_status_counts(db_pool, user: dict, statuses: list[str] | None = None):
    roles = user.get("roles", []) if isinstance(user, dict) else []
    email = user.get("email") if isinstance(user, dict) else None

    is_admin = _has_role_pattern(roles, ADMIN)
    is_contributor = _has_role_pattern(roles, CONTRIBUTOR)
    is_reviewer = _has_role_pattern(roles, REVIEWER)

    print(is_admin, is_contributor, is_reviewer)
    enterprise_mail_name = email.split("@")[0] if email and isinstance(email, str) else None

    if not (is_admin or is_reviewer or (is_contributor and enterprise_mail_name)):
        return [], 0

    filters = []
    values = []
    idx = 1

    if not (is_admin or is_reviewer):
        filters.append(
            f"((src.source_type = 'agent' AND src.owner = ${idx}) OR (src.source_type = 'mcp' AND src.owner = ${idx}))"
        )
        values.append(enterprise_mail_name)
        idx += 1

    if statuses:
        filters.append(f"src.contribution_status = ANY(${idx})")
        values.append(statuses)
        idx += 1

    where_clause = " AND ".join(filters)
    if where_clause:
        where_clause = " AND " + where_clause

    query = f"""
        WITH src AS (
            SELECT
                a.validation_status AS contribution_status,
                a.created_by AS owner,
                'agent' AS source_type
            FROM neump.agent a
            WHERE a.is_active = TRUE

            UNION ALL

            SELECT
                m.status AS contribution_status,
                m.publisher AS owner,
                'mcp' AS source_type
            FROM neump.mcp m
            WHERE m.active = TRUE
        )
        SELECT
            src.contribution_status,
            COUNT(*) AS count,
            SUM(COUNT(*)) OVER() AS total_count
        FROM src
        WHERE 1 = 1
        {where_clause}
        GROUP BY src.contribution_status
    """

    async with db_pool.acquire() as conn:
        rows = await conn.fetch(query, *values)

    total_count = rows[0]["total_count"] if rows else 0
    return rows, total_count
 

async def fetch_combined_department_status_counts(db_pool, user: dict):
    roles = user.get("roles", []) if isinstance(user, dict) else []
    email = user.get("email") if isinstance(user, dict) else None

    is_admin = _has_role_pattern(roles, ADMIN)
    is_contributor = _has_role_pattern(roles, CONTRIBUTOR)
    is_reviewer = _has_role_pattern(roles, REVIEWER)
    enterprise_mail_name = email.split("@")[0] if email and isinstance(email, str) else None

    if not (is_admin or is_reviewer or (is_contributor and enterprise_mail_name)):
        return []

    contributor_filter = ""
    values = []

    if not (is_admin or is_reviewer):
        contributor_filter = """
            AND (
                (src.source_type = 'agent' AND src.owner = $1)
                OR (src.source_type = 'mcp' AND src.owner = $1)
            )
        """
        values.append(enterprise_mail_name)

    query = f"""
        WITH src AS (
            SELECT
                a.department_id AS department_id,
                a.validation_status AS contribution_status,
                a.created_by AS owner,
                'agent' AS source_type
            FROM neump.agent a
            WHERE a.is_active = TRUE

            UNION ALL

            SELECT
                m.department AS department_id,
                m.status AS contribution_status,
                m.publisher AS owner,
                'mcp' AS source_type
            FROM neump.mcp m
            WHERE m.active = TRUE
        )
        SELECT
            src.department_id,
            d.department_name,
            src.contribution_status,
            COUNT(*) AS count
        FROM src
        LEFT JOIN neump.department d
            ON src.department_id = d.department_id
        WHERE 1 = 1
        {contributor_filter}
        GROUP BY src.department_id, d.department_name, src.contribution_status
        ORDER BY src.department_id
    """

    async with db_pool.acquire() as conn:
        rows = await conn.fetch(query, *values)

    return rows

from typing import List, Dict, Any
async def fetchDepartmentService(db_pool) -> List[Dict[str, Any]]:
    """
    Core DB logic: fetch all departments from neump.department.
    """
    try:
        query = """
            SELECT
                department_id,
                department_name,
                description,
                is_active
            FROM neump.department
            ORDER BY department_id;
        """

        async with db_pool.acquire() as connection:
            records = await connection.fetch(query)
            # Convert asyncpg.Record -> dict
            return [dict(r) for r in records]

    except Exception as e:
        print(f"error in fetchDepartmentService: {str(e)}")
        raise Exception(str(e))


async def fetch_agents_with_validations( db_pool, user: dict, agent_name: str | None = None, departments: list[str] | None = None, statuses: list[str] | None = None, ):
    
    roles = user.get("roles", [])
    email = user.get("email")
    groups = user.get("groups", [])
    groups = [
        g.lstrip("/")
        for g in user.get("groups", [])
        if g.lstrip("/") not in {"DefaultProject", "cloveui-group"}
    ]
    all_departments = await fetchDepartmentService(db_pool)

    user_department_ids = [
        d["department_id"]
        for d in all_departments
        if d["department_name"] in set(groups)
    ]

    is_admin = _has_role_pattern(roles, ADMIN)
    is_reviewer = _has_role_pattern(roles, REVIEWER)

    # Extract username
    enterprise_mail_name = None
    if email and isinstance(email, str):
        enterprise_mail_name = email.split("@")[0]

    query = """
        SELECT
            a.agent_id,
            a.name,
            a.agent_type,
            a.version,
            a.contribution_id,
            a.validation_status as contribution_status,
            a.branch,
            a.merge_ref,
            a.created_by,
            a.deployed,
            a.runtime,
            a.repo_url,
            d.department_name,
            CONCAT(
                FLOOR(EXTRACT(EPOCH FROM (a.updated_at - a.created_at)) / 86400),
                ' days ',
                FLOOR((EXTRACT(EPOCH FROM (a.updated_at - a.created_at)) % 86400) / 3600),
                ' hours'
            ) AS duration,
            cv.id,
            cv.validator_id,
            cv.validator_name,
            cv.validator_status
        FROM neump.agent a
        LEFT JOIN neump.department d
            ON a.department_id = d.department_id
        LEFT JOIN neump.contribution_validation cv
            ON a.contribution_id = cv.contribution_id
        WHERE a.is_active = TRUE
    """

    conditions = []
    values = []
    idx = 1

    # Non-admin → restrict by department IDs
    if not (is_admin or is_reviewer):
        if not user_department_ids:
            return []

        conditions.append(f"a.department_id = ANY(${idx})")
        values.append(user_department_ids)
        idx += 1

    # Optional filters
    if agent_name:
        conditions.append(f"a.name ILIKE ${idx}")
        values.append(f"%{agent_name}%")
        idx += 1

    if departments:
        conditions.append(f"d.department_name = ANY(${idx})")
        values.append(departments)
        idx += 1

    if statuses:
        conditions.append(f"a.validation_status = ANY(${idx})")
        values.append(statuses)
        idx += 1

    if conditions:
        query += " AND " + " AND ".join(conditions)

    query += " ORDER BY a.updated_at DESC"

    async with db_pool.acquire() as conn:
        rows = await conn.fetch(query, *values)

    # Post-processing enabled flag
    result = []
    for row in rows:
        row_dict = dict(row)

        if is_admin or is_reviewer:
            row_dict["enabled_for_user"] = True
        else:
            row_dict["enabled_for_user"] = (
                row_dict["created_by"] == enterprise_mail_name
            )

        result.append(row_dict)

    return result

async def fetch_mcps_for_contributions(db_pool, user: dict, mcp_name: str | None = None, departments: list[str] | None = None, statuses: list[str] | None = None):
    roles = user.get("roles", []) if isinstance(user, dict) else []
    email = user.get("email") if isinstance(user, dict) else None
    groups = [
        g.lstrip("/")
        for g in (user.get("groups", []) if isinstance(user, dict) else [])
        if g.lstrip("/") not in {"DefaultProject", "cloveui-group"}
    ]

    all_departments = await fetchDepartmentService(db_pool)
    user_department_ids = [
        d["department_id"]
        for d in all_departments
        if d["department_name"] in set(groups)
    ]

    is_admin = _has_role_pattern(roles, ADMIN)
    is_reviewer = _has_role_pattern(roles, REVIEWER)
    enterprise_mail_name = email.split("@")[0] if email and isinstance(email, str) else None

    department_name_to_id = {
        d["department_name"]: d["department_id"]
        for d in all_departments
    }
    department_id_to_name = {
        d["department_id"]: d["department_name"]
        for d in all_departments
    }

    selected_department_ids = None
    if departments:
        selected_department_ids = [
            department_name_to_id[d]
            for d in departments
            if d in department_name_to_id
        ]
        if not selected_department_ids:
            return []

    async with db_pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT *
            FROM neump.list_mcps(
                p_type => $1,
                p_publisher => $2,
                p_department => $3,
                p_published => $4,
                p_status => $5
            )
            """,
            None,
            None,
            None,
            None,
            None,
        )

    result = []
    for row in rows:
        row_dict = dict(row)

        if not (is_admin or is_reviewer) and row_dict.get("department") not in user_department_ids:
            continue

        if selected_department_ids and row_dict.get("department") not in selected_department_ids:
            continue

        if mcp_name and mcp_name.lower() not in (row_dict.get("name") or "").lower():
            continue

        if statuses and row_dict.get("status") not in statuses:
            continue

        created_at = row_dict.get("created_at")
        last_updated = row_dict.get("last_updated")
        duration = None
        if created_at and last_updated:
            diff_seconds = int((last_updated - created_at).total_seconds())
            days = diff_seconds // 86400
            hours = (diff_seconds % 86400) // 3600
            duration = f"{days} days {hours} hours"

        row_dict["mcp_type"] = row_dict.get("type")
        row_dict["contribution_status"] = row_dict.get("status")
        row_dict["department_name"] = department_id_to_name.get(row_dict.get("department"))
        row_dict["duration"] = duration

        if is_admin or is_reviewer:
            row_dict["enabled_for_user"] = True
        else:
            row_dict["enabled_for_user"] = (row_dict["publisher"] == enterprise_mail_name)

        result.append(row_dict)

    return result


async def fetch_object_storage_config():
    db_pool = await get_db_pool()
    if isinstance(db_pool, DBConnectionError):
        raise Exception(str(db_pool.error))

    query = """
        SELECT
            object_storage_id,
            storage_type,
            bucket_name,
            region,
            access_key,
            secret_key,
            is_active
        FROM neump.object_storage_config
        WHERE is_active = TRUE;
    """

    async with db_pool.acquire() as connection:
        records = await connection.fetch(query)

    object_storage_config = []
    for r in records:
        access_key = None
        secret_key = None

        if r["access_key"]:
            access_key, ok = decrypt_key(r["access_key"])
            if not ok:
                raise Exception("Decryption failed for access_key")

        if r["secret_key"]:
            secret_key, ok = decrypt_key(r["secret_key"])
            if not ok:
                raise Exception("Decryption failed for secret_key")

        object_storage_config.append(
            ObjectStorageConfigModel(
                object_storage_id=r["object_storage_id"],
                storage_type=r["storage_type"],
                bucket_name=r["bucket_name"],
                region=r["region"],
                access_key=access_key,
                secret_key=secret_key,
                is_active=r["is_active"]
            )
        )

    return object_storage_config


async def get_active_object_storage_context():
    storage_configs = await fetch_object_storage_config()

    if not storage_configs:
        raise RuntimeError("No active object storage config found")

    storage = storage_configs[0]

    creds = {
        "access_key": storage.access_key,
        "secret_key": storage.secret_key,
        "bucket_name": storage.bucket_name,
        "region": storage.region,
    }

    encoded_creds = base64.b64encode(
        json.dumps(creds).encode()
    ).decode()

    return {
        "storage": storage,
        "encoded_creds": encoded_creds,
    }


async def upload_to_object_store(content, file_name, file_path, content_type: str = "application/json"):
    try:
        normalized_content = content
        if content_type == "application/json" and isinstance(content, str):
            try:
                normalized_content = json.loads(content)
            except Exception:
                normalized_content = content

        storage_context = await get_active_object_storage_context()
        storage = storage_context["storage"]
        encoded_creds = storage_context["encoded_creds"]

        storage_type = storage.storage_type

        mcp_servers = {
            "MCP_STORE": {
                "url": f"{os.getenv('STORAGE_MCP_URL')}",
                "transport": "streamable_http"
            }
        }

        client = MultiServerMCPClient(mcp_servers)

        tools_list = await client.get_tools()
        tools = {tool.name: tool for tool in tools_list}

        if "create_file" not in tools:
            raise RuntimeError("create_file tool not found")

        create_file_tool = tools["create_file"]

        # Directly call create_file with credentials included
        return await create_file_tool.ainvoke(
            {
                "storage_type": storage_type,
                "credentials": encoded_creds,
                "file_path": file_path,
                "file_name": file_name,
                "content": normalized_content,
                "content_type": content_type,
            }
        )

    except Exception as e:
        print("Upload error:", str(e))
        raise


async def fetch_from_object_store(file_path, file_name):
    try:
        storage_context = await get_active_object_storage_context()
        storage = storage_context["storage"]
        encoded_creds = storage_context["encoded_creds"]

        # Call read_file tool
        async with Client(f"{os.getenv('STORAGE_MCP_URL')}") as client:
            response = await client.call_tool(
                "read_file",
                {
                    "storage_type": storage.storage_type,
                    "credentials": encoded_creds,
                    "file_path": file_path,
                    "file_name": file_name,
                }
            )

            return response.structured_content

    except Exception as e:
        print("Fetch document error:", str(e))
        raise

def _merge_json(existing: dict, updates: dict) -> dict:
    for key, value in updates.items():
        if (
            key in existing
            and isinstance(existing[key], dict)
            and isinstance(value, dict)
        ):
            existing[key] = _merge_json(existing[key], value)
        else:
            existing[key] = value
    return existing


def _normalize_manifest_payload(payload):
    if isinstance(payload, dict):
        if "content" in payload:
            payload = payload["content"]
        elif "result" in payload and isinstance(payload["result"], (dict, str, list)):
            payload = payload["result"]

    if isinstance(payload, list) and payload:
        first_item = payload[0]
        if isinstance(first_item, dict) and "text" in first_item:
            payload = first_item["text"]

    if isinstance(payload, str):
        return json.loads(payload)

    if isinstance(payload, dict):
        return payload

    raise ValueError("Unsupported manifest format from object store")


async def update_data_object_store(file_path, file_name, updates: dict, update_handler: Callable | None = None):
    try:
        existing_manifest_raw = await fetch_from_object_store(file_path, file_name)
        existing_manifest = _normalize_manifest_payload(existing_manifest_raw)

        if not isinstance(existing_manifest, dict):
            raise ValueError("Manifest content must be a JSON object")

        if update_handler:
            updated_manifest = update_handler(existing_manifest, updates)
        else:
            updated_manifest = _merge_json(existing_manifest, updates)

        if isinstance(updated_manifest, dict):
            updated_manifest["lastUpdated"] = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")

        upload_response = await upload_to_object_store(
            content=updated_manifest,
            file_name=file_name,
            file_path=file_path,
        )

        return {
            "status": "success",
            "message": "Manifest updated successfully",
            "file_path": file_path,
            "file_name": file_name,
            "upload_response": upload_response,
        }

    except Exception as e:
        print("Update object store error:", str(e))
        raise


async def fetch_agent_details(db_pool, agent_id: int):
    query = """
        SELECT
            agent_id,
            contribution_id,
            name,
            repo_url,
            branch,
            version,
            created_by
        FROM neump.agent
        WHERE agent_id = $1
        LIMIT 1
    """

    async with db_pool.acquire() as connection:
        row = await connection.fetchrow(query, agent_id)

    return dict(row) if row else None


async def update_agent_runtime_and_status_by_contribution_id(db_pool, contribution_id: str, runtime_name: str, agent_endpoint: str | None = None) -> bool:
    query = """
        UPDATE neump.agent
        SET runtime = $1,
            agent_endpoint = $2,
            validation_status = 'packaged',
            updated_at = now()
        WHERE contribution_id = $3::uuid
    """

    async with db_pool.acquire() as connection:
        result = await connection.execute(query, runtime_name, agent_endpoint, contribution_id)

    return result == "UPDATE 1"


async def activate_agent_contribution(db_pool, agent_id: int) -> bool:
    query = """
        UPDATE neump.agent
        SET deployed = TRUE,
            is_publish = TRUE,
            updated_at = now()
        WHERE agent_id = $1
    """

    async with db_pool.acquire() as connection:
        result = await connection.execute(query, agent_id)

    return result == "UPDATE 1"

async def get_contribution_id_by_agent_id(db_pool, agent_id: int):
    async with db_pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT contribution_id
            FROM neump.agent
            WHERE agent_id = $1
            """,
            agent_id
        )

        if not row:
            return None

        return str(row["contribution_id"])
