import base64
from uuid import UUID
from datetime import datetime, timezone
from urllib.parse import urlparse
import re
import logging
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchObjectStorageConfigSchema import ObjectStorageConfigModel
from fastmcp import Client
import json
import os
from typing import Callable
from dotenv import load_dotenv
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR, REVIEWER
from services.appConfigServicegraphql import get_config_by_type_and_name

# Quiet the noisy streamable-HTTP transport logger. It emits an INFO line for
# every "Received session ID" and GET-stream reconnect, which floods the pod
# logs and makes it look like sessions are leaking. Raising it to WARNING keeps
# only real problems while our own [MCP] open/close markers remain visible.
logging.getLogger("mcp.client.streamable_http").setLevel(logging.WARNING)

if os.path.exists(".env"):
    load_dotenv()


def build_skill_repo_name(name: str | None) -> str:
    if not name or not isinstance(name, str):
        return ""

    words = [word for word in name.split() if word]
    if len(words) <= 1:
        return words[0] if words else ""

    return "".join(word[:1].upper() + word[1:] for word in words)


def _normalize_repo_segment(value: str | None) -> str:
    if not value or not isinstance(value, str):
        return ""

    normalized = re.sub(r"[^a-z0-9]+", "", value.strip().lower())
    return normalized


def _normalize_display_name_segment(value: str | None) -> str:
    if not value or not isinstance(value, str):
        return ""

    normalized = value.strip().lower()
    if not normalized:
        return ""

    if re.search(r"\s", normalized):
        normalized = re.sub(r"\s+", "", normalized)

    normalized = re.sub(r"[^a-z0-9_-]", "", normalized)
    return normalized


def build_contribution_repo_name(display_name: str | None, asset_type: str | None, app_url: str | None = None) -> str:
    resolved_app_url = (app_url or os.getenv("APP_URL") or "").strip()
    app_name = ""

    if resolved_app_url:
        parsed = urlparse(resolved_app_url)
        host = (parsed.netloc or parsed.path or "").strip().lower()
        if host:
            app_name = host.split(".")[0]

    name_part = _normalize_display_name_segment(display_name)
    asset_part = _normalize_repo_segment(asset_type)
    app_part = _normalize_repo_segment(app_name)

    return "_".join([part for part in [app_part, asset_part, name_part] if part])


def build_contribution_repo_identifier(organization: str | None, display_name: str | None, asset_type: str | None) -> str:
    repo_name = build_contribution_repo_name(display_name, asset_type)

    if organization:
        return f"{organization}/{repo_name}"

    return repo_name


def build_skill_repo_identifier(organization: str | None, name: str | None) -> str:
    repo_name = build_contribution_repo_name(name, "skill")

    if organization:
        return f"{organization}/{repo_name}"

    return repo_name


async def fetch_department_name(db_pool, department_id: int | None) -> str:
    if not department_id:
        return ""

    async with db_pool.acquire() as connection:
        row = await connection.fetchrow(
            """
            SELECT department_name
            FROM neump.department
            WHERE department_id = $1
            LIMIT 1
            """,
            department_id,
        )

    return (row["department_name"] if row and row.get("department_name") else "")


async def fetch_domain_names(db_pool, domain_ids: list[int] | None) -> list[str]:
    if not domain_ids:
        return []

    async with db_pool.acquire() as connection:
        rows = await connection.fetch(
            """
            SELECT domain_name
            FROM neump.domain
            WHERE domain_id = ANY($1::int[])
            ORDER BY domain_id
            """,
            domain_ids,
        )

    return [row["domain_name"] for row in rows if row and row.get("domain_name")]

async def create_agent(db_pool, **data):
    try:
        async with db_pool.acquire() as conn:
            existing = await conn.fetchval( "SELECT agent_id FROM neump.agent WHERE LOWER(name) = LOWER($1)", data.get("name") )
            if existing:
                return False, None, "Agent already exists"
            
            agent_id = await conn.fetchval(
                """
                INSERT INTO neump.agent (
                    agent_type, contribution_id, name, description, audience, version, capabilities, domain_ids, department_id,
                    repo_url, branch, validation_status, a2a_compliant, mcp_compliant,
                    time_saved_per_exec, cost_per_exec, est_roi, est_time_per_month, est_net_val_per_month, created_by, catalog_id, catalog_data_id,
                    usage, integration
                )
                VALUES (
                    $1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,
                    $15,$16,$17,$18,$19,$20,$21,$22,$23,$24
                )
                RETURNING agent_id
                """,
                data.get("agent_type"), data.get("contribution_id"), data.get("name"), data.get("description"), data.get("audience"), data.get("version"), data.get("capabilities"), data.get("domain_ids"), data.get("department_id"),
                data.get("repo_url"), data.get("branch"), "submitted", data.get("a2a_compliant", True), data.get("mcp_compliant", False),
                data.get("time_saved_per_exec", 0), data.get("cost_per_exec", 0), data.get("est_roi", 0), data.get("est_time_per_month", 0), data.get("est_net_val_per_month", 0), data.get("created_by"),
                data.get("catalog_id", []), data.get("catalog_data_id", []), data.get("usage"), data.get("integration")
            )
        return True, agent_id, None

    except Exception as e:
        return False, None, str(e)


async def create_skill(db_pool, **data):
    try:
        async with db_pool.acquire() as conn:
            usage = data.get("usage")
            usage_json = json.dumps(usage) if usage is not None else json.dumps({"rating": "4.8", "total_runs": "10"})

            skill_id = await conn.fetchval(
                """
                INSERT INTO neump.skill (
                    contribution_id,
                    name,
                    description,
                    type,
                    version,
                    publisher,
                    license,
                    executable,
                    domain,
                    department,
                    capabilities,
                    integrations,
                    published,
                    active,
                    status,
                    repo_url,
                    branch,
                    merge_ref,
                    catalog,
                    catalog_data,
                    runtime,
                    deployed,
                    usage,
                    created_by,
                    updated_by
                )
                VALUES (
                    $1,$2,$3,$4,$5,$6,$7,$8,$9,$10,
                    $11,$12,$13,$14,$15,$16,$17,$18,
                    $19,$20,$21,$22,$23::jsonb,$24,$25
                )
                RETURNING id
                """,
                data.get("contribution_id"),
                data.get("name"),
                data.get("description"),
                data.get("skill_type"),
                data.get("version"),
                data.get("publisher") or data.get("created_by"),
                data.get("license"),
                data.get("executable", True),
                data.get("domain"),
                data.get("department"),
                data.get("capabilities"),
                data.get("integrations"),
                False,
                True,
                "submitted",
                data.get("repo_url"),
                data.get("branch"),
                "",
                data.get("catalog", []),
                data.get("catalog_data", []),
                data.get("runtime"),
                data.get("skill_type") == "deployed",
                usage_json,
                data.get("created_by"),
                data.get("updated_by") or data.get("created_by"),
            )

        return True, skill_id, None

    except Exception as e:
        if getattr(e, "sqlstate", None) == "23505":
            return False, None, "Skill name already exists"

        if "Skill name" in str(e) and "already exists" in str(e):
            return False, None, "Skill name already exists"

        return False, None, str(e)


async def create_plugin(db_pool, **data):
    query = """
        INSERT INTO neump.plugin (
            contribution_id, name, description, type, version, publisher, platform, license,
            domain, department, capabilities, published, active, status,
            repo_url, branch, merge_ref, catalog, catalog_data, usage, created_by, updated_by
        )
        VALUES (
            $1,$2,$3,$4,$5,$6,$7,$8,$9,$10,
            $11,$12,$13,$14,$15,$16,$17,$18,
            $19,$20::jsonb,$21,$22
        )
        RETURNING id
    """

    try:
        values = (
            data.get("contribution_id"), data.get("name"), data.get("description"), data.get("plugin_type"),
            data.get("version"), data.get("publisher") or data.get("created_by"), data.get("platform"), data.get("license"),
            data.get("domain"), data.get("department"), data.get("capabilities"),
            False, True, "submitted", data.get("repo_url"), data.get("branch"), "",
            data.get("catalog", []), data.get("catalog_data", []), json.dumps(data["usage"]),
            data.get("created_by"), data.get("updated_by") or data.get("created_by"),
        )

        async with db_pool.acquire() as conn:
            plugin_id = await conn.fetchval(query, *values)

        return True, plugin_id, None

    except Exception as e:
        if getattr(e, "sqlstate", None) == "23505":
            return False, None, "Plugin name already exists"

        if "Plugin name" in str(e) and "already exists" in str(e):
            return False, None, "Plugin name already exists"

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


async def update_plugin_approve_status(db_pool, plugin_id: int, branch: str | None = None, updated_by: str | None = None) -> bool:
    async with db_pool.acquire() as conn:
        result = await conn.execute(
            """
            UPDATE neump.plugin
            SET status = 'approved',
                branch = COALESCE($1, branch),
                merge_ref = '',
                updated_by = $2,
                last_updated = now()
            WHERE id = $3
            """,
            branch,
            updated_by,
            plugin_id,
        )

        return result == "UPDATE 1"


async def update_skill_review_status(db_pool, skill_id: int, merge_ref: str, updated_by: str | None = None) -> bool:
    async with db_pool.acquire() as conn:
        result = await conn.execute(
            """
            UPDATE neump.skill
            SET status = 'in_review',
                merge_ref = $1,
                updated_by = $2,
                last_updated = now()
            WHERE id = $3
            """,
            merge_ref,
            updated_by,
            skill_id,
        )

        return result == "UPDATE 1"


async def update_plugin_reject_status(db_pool, plugin_id: int, updated_by: str | None = None) -> bool:
    async with db_pool.acquire() as conn:
        result = await conn.execute(
            """
            UPDATE neump.plugin
            SET status = 'rejected',
                published = FALSE,
                merge_ref = '',
                updated_by = $1,
                last_updated = now()
            WHERE id = $2
            """,
            updated_by,
            plugin_id,
        )

        return result == "UPDATE 1"


async def update_skill_approve_status(db_pool, skill_id: int, branch: str | None = None, updated_by: str | None = None) -> bool:
    async with db_pool.acquire() as conn:
        result = await conn.execute(
            """
            UPDATE neump.skill
            SET status = 'approved',
                branch = COALESCE($1, branch),
                merge_ref = '',
                updated_by = $2,
                last_updated = now()
            WHERE id = $3
            """,
            branch,
            updated_by,
            skill_id,
        )

        return result == "UPDATE 1"


async def update_plugin_status(db_pool, plugin_id: int, status: str, updated_by: str | None = None) -> bool:
    async with db_pool.acquire() as conn:
        result = await conn.execute(
            """
            UPDATE neump.plugin
            SET status = $1,
                updated_by = $2,
                last_updated = now()
            WHERE id = $3
            """,
            status,
            updated_by,
            plugin_id,
        )

        return result == "UPDATE 1"


async def update_skill_reject_status(db_pool, skill_id: int, updated_by: str | None = None) -> bool:
    async with db_pool.acquire() as conn:
        result = await conn.execute(
            """
            UPDATE neump.skill
            SET status = 'rejected',
                published = FALSE,
                merge_ref = '',
                updated_by = $1,
                last_updated = now()
            WHERE id = $2
            """,
            updated_by,
            skill_id,
        )

        return result == "UPDATE 1"


async def update_skill_status(db_pool, skill_id: int, status: str, updated_by: str | None = None) -> bool:
    async with db_pool.acquire() as conn:
        result = await conn.execute(
            """
            UPDATE neump.skill
            SET status = $1,
                updated_by = $2,
                last_updated = now()
            WHERE id = $3
            """,
            status,
            updated_by,
            skill_id,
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

    is_admin = ADMIN in roles
    is_contributor = CONTRIBUTOR in roles
    is_reviewer = REVIEWER in roles

    enterprise_mail_name = email.split("@")[0] if email and isinstance(email, str) else None

    if not (is_admin or is_reviewer or (is_contributor and enterprise_mail_name)):
        return [], 0

    filters = []
    values = []
    idx = 1

    if not (is_admin or is_reviewer):
        filters.append(
            f"((src.source_type = 'agent' AND src.owner = ${idx}) OR (src.source_type = 'mcp' AND src.owner = ${idx}) OR (src.source_type = 'skill' AND src.owner = ${idx}) OR (src.source_type = 'plugin' AND src.owner = ${idx}))"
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

            UNION ALL

            SELECT
                s.status AS contribution_status,
                s.created_by AS owner,
                'skill' AS source_type
            FROM neump.skill s
            WHERE s.active = TRUE

            UNION ALL

            SELECT
                p.status AS contribution_status,
                p.created_by AS owner,
                'plugin' AS source_type
            FROM neump.plugin p
            WHERE p.active = TRUE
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

    is_admin = ADMIN in roles
    is_contributor = CONTRIBUTOR in roles
    is_reviewer = REVIEWER in roles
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
                OR (src.source_type = 'skill' AND src.owner = $1)
                OR (src.source_type = 'plugin' AND src.owner = $1)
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

            UNION ALL

            SELECT
                s.department AS department_id,
                s.status AS contribution_status,
                s.created_by AS owner,
                'skill' AS source_type
            FROM neump.skill s
            WHERE s.active = TRUE

            UNION ALL

            SELECT
                p.department AS department_id,
                p.status AS contribution_status,
                p.created_by AS owner,
                'plugin' AS source_type
            FROM neump.plugin p
            WHERE p.active = TRUE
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
    # groups = user.get("groups", [])
    # groups = [
    #     g.lstrip("/")
    #     for g in user.get("groups", [])
    #     if g.lstrip("/") not in {"DefaultProject", "cloveui-group"}
    # ]
    # all_departments = await fetchDepartmentService(db_pool)

    # user_department_ids = [
    #     d["department_id"]
    #     for d in all_departments
    #     if d["department_name"] in set(groups)
    # ]

    is_admin = ADMIN in roles
    is_reviewer = REVIEWER in roles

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
            a.a2a_compliant,
            a.mcp_compliant,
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
    # if not (is_admin or is_reviewer):
    #     if not user_department_ids:
    #         return []

    #     conditions.append(f"a.department_id = ANY(${idx})")
    #     values.append(user_department_ids)
    #     idx += 1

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


async def fetch_skills_for_contributions(db_pool, user: dict, skill_name: str | None = None, departments: list[str] | None = None, statuses: list[str] | None = None):
    roles = user.get("roles", []) if isinstance(user, dict) else []
    email = user.get("email") if isinstance(user, dict) else None

    is_admin = ADMIN in roles
    is_reviewer = REVIEWER in roles

    enterprise_mail_name = None
    if email and isinstance(email, str):
        enterprise_mail_name = email.split("@")[0]

    query = """
        SELECT
            s.id,
            s.contribution_id,
            s.asset_id,
            s.name,
            s.type AS skill_type,
            s.executable,
            s.version,
            s.status AS contribution_status,
            s.repo_url,
            s.branch,
            s.merge_ref,
            s.publisher,
            s.department,
            s.published,
            s.deployed,
            s.usage,
            s.created_by,
            s.created_at,
            s.last_updated,
            d.department_name,
            CONCAT(
                FLOOR(EXTRACT(EPOCH FROM (s.last_updated - s.created_at)) / 86400),
                ' days ',
                FLOOR((EXTRACT(EPOCH FROM (s.last_updated - s.created_at)) % 86400) / 3600),
                ' hours'
            ) AS duration
        FROM neump.skill s
        LEFT JOIN neump.department d
            ON s.department = d.department_id
        WHERE s.active = TRUE
    """

    conditions = []
    values = []
    idx = 1

    if skill_name:
        conditions.append(f"s.name ILIKE ${idx}")
        values.append(f"%{skill_name}%")
        idx += 1

    if departments:
        conditions.append(f"d.department_name = ANY(${idx})")
        values.append(departments)
        idx += 1

    if statuses:
        conditions.append(f"s.status = ANY(${idx})")
        values.append(statuses)
        idx += 1

    if conditions:
        query += " AND " + " AND ".join(conditions)

    query += " ORDER BY s.last_updated DESC"

    async with db_pool.acquire() as conn:
        rows = await conn.fetch(query, *values)

    result = []
    for row in rows:
        row_dict = dict(row)

        if is_admin or is_reviewer:
            row_dict["enabled_for_user"] = True
        else:
            row_dict["enabled_for_user"] = (
                row_dict["created_by"] == enterprise_mail_name
            )

        row_dict["asset_id"] = row_dict["asset_id"] or f"skill_{row_dict['id']}"

        result.append(row_dict)

    return result


async def fetch_plugins_for_contributions(db_pool, user: dict, plugin_name: str | None = None, departments: list[str] | None = None, statuses: list[str] | None = None):
    roles = user.get("roles", []) if isinstance(user, dict) else []
    email = user.get("email") if isinstance(user, dict) else None

    is_admin = ADMIN in roles
    is_reviewer = REVIEWER in roles

    enterprise_mail_name = None
    if email and isinstance(email, str):
        enterprise_mail_name = email.split("@")[0]

    query = """
        SELECT
            p.id,
            p.contribution_id,
            p.asset_id,
            p.name,
            p.type AS plugin_type,
            p.version,
            p.status AS contribution_status,
            p.repo_url,
            p.branch,
            p.merge_ref,
            p.publisher,
            p.platform,
            p.department,
            p.published,
            p.usage,
            p.created_by,
            p.created_at,
            p.last_updated,
            d.department_name,
            CONCAT(
                FLOOR(EXTRACT(EPOCH FROM (p.last_updated - p.created_at)) / 86400),
                ' days ',
                FLOOR((EXTRACT(EPOCH FROM (p.last_updated - p.created_at)) % 86400) / 3600),
                ' hours'
            ) AS duration
        FROM neump.plugin p
        LEFT JOIN neump.department d
            ON p.department = d.department_id
        WHERE p.active = TRUE
    """

    conditions = []
    values = []
    idx = 1

    if plugin_name:
        conditions.append(f"p.name ILIKE ${idx}")
        values.append(f"%{plugin_name}%")
        idx += 1

    if departments:
        conditions.append(f"d.department_name = ANY(${idx})")
        values.append(departments)
        idx += 1

    if statuses:
        conditions.append(f"p.status = ANY(${idx})")
        values.append(statuses)
        idx += 1

    if conditions:
        query += " AND " + " AND ".join(conditions)

    query += " ORDER BY p.last_updated DESC"

    async with db_pool.acquire() as conn:
        rows = await conn.fetch(query, *values)

    result = []
    for row in rows:
        row_dict = dict(row)

        if is_admin or is_reviewer:
            row_dict["enabled_for_user"] = True
        else:
            row_dict["enabled_for_user"] = (
                row_dict["created_by"] == enterprise_mail_name
            )

        row_dict["asset_id"] = row_dict["asset_id"] or f"plugin_{row_dict['id']}"

        result.append(row_dict)

    return result


async def fetch_mcps_for_contributions(db_pool, user: dict, mcp_name: str | None = None, departments: list[str] | None = None, statuses: list[str] | None = None):
    roles = user.get("roles", []) if isinstance(user, dict) else []
    email = user.get("email") if isinstance(user, dict) else None
    # groups = user.get("groups", [])
    # groups = [
    #     g.lstrip("/")
    #     for g in user.get("groups", [])
    #     if g.lstrip("/") not in {"DefaultProject", "cloveui-group"}
    # ]
    # all_departments = await fetchDepartmentService(db_pool)

    # user_department_ids = [
    #     d["department_id"]
    #     for d in all_departments
    #     if d["department_name"] in set(groups)
    # ]

    is_admin = ADMIN in roles
    is_reviewer = REVIEWER in roles

    enterprise_mail_name = None
    if email and isinstance(email, str):
        enterprise_mail_name = email.split("@")[0]

    query = """
        SELECT
            m.id,
            m.name,
            m.type AS mcp_type,
            m.version,
            m.status AS contribution_status,
            m.merge_ref,
            m.publisher,
            m.department,
            m.published,
            m.deployed,
            m.created_at,
            m.last_updated,
            d.department_name,
            CONCAT(
                FLOOR(EXTRACT(EPOCH FROM (m.last_updated - m.created_at)) / 86400),
                ' days ',
                FLOOR((EXTRACT(EPOCH FROM (m.last_updated - m.created_at)) % 86400) / 3600),
                ' hours'
            ) AS duration
        FROM neump.mcp m
        LEFT JOIN neump.department d
            ON m.department = d.department_id
        WHERE m.active = TRUE
    """

    conditions = []
    values = []
    idx = 1

    # Non-admin → restrict by department IDs
    # if not (is_admin or is_reviewer):
    #     if not user_department_ids:
    #         return []

    #     conditions.append(f"m.department = ANY(${idx})")
    #     values.append(user_department_ids)
    #     idx += 1

    # Optional filters
    if mcp_name:
        conditions.append(f"m.name ILIKE ${idx}")
        values.append(f"%{mcp_name}%")
        idx += 1

    if departments:
        conditions.append(f"d.department_name = ANY(${idx})")
        values.append(departments)
        idx += 1

    if statuses:
        conditions.append(f"m.status = ANY(${idx})")
        values.append(statuses)
        idx += 1

    if conditions:
        query += " AND " + " AND ".join(conditions)

    query += " ORDER BY m.last_updated DESC"

    async with db_pool.acquire() as conn:
        rows = await conn.fetch(query, *values)

    result = []
    for row in rows:
        row_dict = dict(row)

        if is_admin or is_reviewer:
            row_dict["enabled_for_user"] = True
        else:
            row_dict["enabled_for_user"] = (
                row_dict["publisher"] == enterprise_mail_name
            )

        row_dict["asset_id"] = f"mcp_{row_dict['id']}"

        result.append(row_dict)

    return result

async def fetch_object_storage_config():
    db_pool = await get_db_pool()
    if isinstance(db_pool, DBConnectionError):
        raise Exception(str(db_pool.error))

    storage_config = await get_config_by_type_and_name(db_pool, "OBJECTSTORE", "AWSS3")

    if not storage_config:
        return []

    config_data = storage_config.get("config_data") or {}
    secret_data = storage_config.get("secret_data") or {}

    return [
        ObjectStorageConfigModel(
            object_storage_id=storage_config.get("id"),
            storage_type=config_data.get("storage_type"),
            bucket_name=config_data.get("bucket_name"),
            region=config_data.get("region"),
            access_key=secret_data.get("access_key"),
            secret_key=secret_data.get("secret_key"),
            is_active=storage_config.get("is_active", True),
        )
    ]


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

        # Use fastmcp Client so the MCP session is deterministically closed
        # on exit (via the async context manager) rather than leaking a new
        # session per tool discovery / invocation.
        print("[MCP] Opening fastmcp session (tool='create_file')")
        async with Client(f"{os.getenv('STORAGE_MCP_URL')}") as client:
            print("[MCP] Session OPENED (upload_to_object_store)")
            try:
                response = await client.call_tool(
                    "create_file",
                    {
                        "storage_type": storage_type,
                        "credentials": encoded_creds,
                        "file_path": file_path,
                        "file_name": file_name,
                        "content": normalized_content,
                        "content_type": content_type,
                    },
                )

                # Preserve the original MultiServerMCPClient response shape
                # (a list of text content blocks) so existing callers that read
                # tool_response[0]["text"] continue to work.
                content_blocks = getattr(response, "content", None) or []
                return [
                    {
                        "type": getattr(block, "type", "text"),
                        "text": getattr(block, "text", ""),
                    }
                    for block in content_blocks
                ]
            finally:
                print("[MCP] Closing fastmcp session (upload_to_object_store)")
        print("[MCP] Session CLOSED (upload_to_object_store)")

    except Exception as e:
        print("Upload error:", str(e))
        raise


async def fetch_from_object_store(file_path, file_name):
    try:
        storage_context = await get_active_object_storage_context()
        storage = storage_context["storage"]
        encoded_creds = storage_context["encoded_creds"]

        # Call read_file tool
        print("[MCP] Opening fastmcp session (tool='read_file')")
        async with Client(f"{os.getenv('STORAGE_MCP_URL')}") as client:
            print("[MCP] Session OPENED (fetch_from_object_store)")
            try:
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
            finally:
                print("[MCP] Closing fastmcp session (fetch_from_object_store)")
        print("[MCP] Session CLOSED (fetch_from_object_store)")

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
            now_iso = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
            timestamp_key = "lastUpdated" if "lastUpdated" in updated_manifest else "last_updated"
            updated_manifest[timestamp_key] = now_iso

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


async def fetch_skill_details(db_pool, skill_id: int):
    query = """
        SELECT
            id,
            contribution_id,
            name,
            type,
            executable,
            repo_url,
            branch,
            merge_ref,
            status,
            active
        FROM neump.skill
        WHERE id = $1
        LIMIT 1
    """

    async with db_pool.acquire() as connection:
        row = await connection.fetchrow(query, skill_id)

    return dict(row) if row else None


async def fetch_plugin_details(db_pool, plugin_id: int):
    query = """
        SELECT
            id,
            contribution_id,
            name,
            type,
            repo_url,
            branch,
            merge_ref,
            status,
            active
        FROM neump.plugin
        WHERE id = $1
        LIMIT 1
    """

    async with db_pool.acquire() as connection:
        row = await connection.fetchrow(query, plugin_id)

    return dict(row) if row else None


async def update_plugin_status(db_pool, plugin_id: int, status: str, updated_by: str | None = None) -> bool:
    async with db_pool.acquire() as conn:
        result = await conn.execute(
            """
            UPDATE neump.plugin
            SET status = $1,
                updated_by = $2,
                last_updated = now()
            WHERE id = $3
            """,
            status,
            updated_by,
            plugin_id,
        )

        return result == "UPDATE 1"


async def update_plugin_review_status(db_pool, plugin_id: int, merge_ref: str, updated_by: str | None = None) -> bool:
    async with db_pool.acquire() as conn:
        result = await conn.execute(
            """
            UPDATE neump.plugin
            SET status = 'in_review',
                merge_ref = $1,
                updated_by = $2,
                last_updated = now()
            WHERE id = $3
            """,
            merge_ref,
            updated_by,
            plugin_id,
        )

        return result == "UPDATE 1"


async def update_agent_runtime_and_status_by_contribution_id(db_pool, contribution_id: str, runtime_name: str, agent_endpoint: str | None = None, has_ui: bool | None = None) -> bool:
    query = """
        UPDATE neump.agent
        SET runtime = $1,
            agent_endpoint = $2,
            has_ui = $3,
            validation_status = 'packaged',
            updated_at = now()
        WHERE contribution_id = $4::uuid
    """

    async with db_pool.acquire() as connection:
        result = await connection.execute(query, runtime_name, agent_endpoint, has_ui, contribution_id)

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


async def activate_skill_contribution(db_pool, skill_id: int, updated_by: str | None = None) -> bool:
    query = """
        UPDATE neump.skill
        SET published = TRUE,
            deployed = TRUE,
            updated_by = $1,
            last_updated = now()
        WHERE id = $2
    """

    async with db_pool.acquire() as connection:
        result = await connection.execute(query, updated_by, skill_id)

    return result == "UPDATE 1"


async def activate_plugin_contribution(db_pool, plugin_id: int, updated_by: str | None = None) -> bool:
    query = """
        UPDATE neump.plugin
        SET published = TRUE,
            updated_by = $1,
            last_updated = now()
        WHERE id = $2
    """

    async with db_pool.acquire() as connection:
        result = await connection.execute(query, updated_by, plugin_id)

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


async def get_scm_config_from_app_config(pool):
    # Look up the active SCM config. Supports ADO and GITLAB.
    scm = (
        await get_config_by_type_and_name(pool, "SCM", "ADO")
        or await get_config_by_type_and_name(pool, "SCM", "GITLAB")
    )

    if not scm:
        raise ValueError("SCM config not found")

    # config_data / secret_data values are already decrypted by _row_to_dict.
    # ADO example:
    #   config_data -> repo_url: "https://dev.azure.com", organization: "contribution", workspace: ""
    #   secret_data -> service_account_name: "...", token: "..."
    # GitLab example:
    #   config_data -> repo_url: "https://gitlab.com", organization: "my-group"
    #   secret_data -> token: "..."
    scm_config_data = scm.get("config_data") or {}
    scm_secret_data = scm.get("secret_data") or {}

    repo_url = scm_config_data.get("repo_url")
    organization = scm_config_data.get("organization")
    token = scm_secret_data.get("token")
    scm_name = scm.get("config_name")
    scm_type = None

    if scm_name == "GITLAB":
        scm_type = "gitlab"
    elif scm_name == "GITHUB_ENTERPRISE":
        scm_type = "github"
    elif scm_name == "ADO":
        scm_type = "ado"

    if not token:
        raise ValueError("Invalid SCM config")

    # Generic SCM shape for both GitLab and ADO:
    #   namespace                -> organization (GitLab group) / ADO organization
    #   workspace                -> "" for GitLab, ADO project for ADO
    #   service_account_username -> "" for GitLab, service account for ADO
    if scm_type == "ado":
        # New DB shape maps directly (no URL parsing needed):
        #   base_url  = repo_url            (e.g. https://dev.azure.com)
        #   namespace = organization       (ADO organization, e.g. contribution)
        #   workspace = workspace          (ADO project)
        base_url = repo_url
        namespace = organization
        workspace = scm_config_data.get("workspace") or ""
        service_account_username = (
            scm_secret_data.get("service_account_name")
            or scm_config_data.get("service_account_name")
            or os.getenv("SCM_SERVICE_ACCOUNT_USERNAME")
            or ""
        )
    else:
        # GitLab (and other non-ADO) types.
        base_url = repo_url
        namespace = organization
        workspace = ""
        service_account_username = ""

    return {
        "repo_url": base_url,
        "base_url": base_url,
        "token": token,
        "scm_name": scm_name,
        "scm_type": scm_type,
        "namespace": namespace,
        "workspace": workspace,
        "service_account_username": service_account_username,
    }
