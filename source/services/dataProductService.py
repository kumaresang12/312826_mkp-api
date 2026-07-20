import json

from services.auth.contibution_roles import ADMIN, REVIEWER


async def create_data_product(db_pool, **data):
    try:
        usage = data.get("usage")
        usage_json = (
            json.dumps(usage)
            if usage is not None
            else json.dumps({"rating": "4.8"})
        )

        async with db_pool.acquire() as conn:
            data_product_id = await conn.fetchval(
                """
                INSERT INTO neump.dataproduct (
                    contribution_id,
                    name,
                    description,
                    type,
                    version,
                    publisher,
                    domain,
                    department,
                    catalog,
                    catalog_data,
                    usage,
                    published,
                    active,
                    status,
                    updated_by
                )
                VALUES (
                    $1, $2, $3, $4, $5,
                    $6, $7, $8, $9, $10,
                    $11::jsonb,
                    FALSE, TRUE, 'submitted', $12
                )
                RETURNING id
                """,
                data.get("contribution_id"),
                data.get("name"),
                data.get("description"),
                data.get("type"),
                data.get("version"),
                data.get("publisher"),
                data.get("domain") or [],
                data.get("department"),
                data.get("catalog") or [],
                data.get("catalog_data") or [],
                usage_json,
                data.get("updated_by"),
            )

        return True, data_product_id, None

    except Exception as e:
        if getattr(e, "sqlstate", None) == "23505":
            return False, None, "Data product name already exists"

        if "Data product name" in str(e) and "already exists" in str(e):
            return False, None, "Data product name already exists"

        return False, None, str(e)


async def fetch_data_products_for_contributions(
    db_pool,
    user: dict,
    name: str | None = None,
    departments: list[str] | None = None,
    statuses: list[str] | None = None,
):
    roles = user.get("roles", []) if isinstance(user, dict) else []
    email = user.get("email") if isinstance(user, dict) else None

    is_admin = ADMIN in roles
    is_reviewer = REVIEWER in roles

    enterprise_mail_name = None
    if email and isinstance(email, str):
        enterprise_mail_name = email.split("@")[0]

    query = """
        SELECT
            dp.id,
            dp.contribution_id,
            dp.asset_id,
            dp.name,
            dp.description,
            dp.type AS data_product_type,
            dp.version,
            dp.publisher,
            dp.domain,
            dp.department,
            dp.published,
            dp.status AS contribution_status,
            dp.catalog,
            dp.catalog_data,
            dp.usage,
            dp.created_at,
            dp.last_updated,
            d.department_name,
            CONCAT(
                FLOOR(EXTRACT(EPOCH FROM (dp.last_updated - dp.created_at)) / 86400),
                ' days ',
                FLOOR((EXTRACT(EPOCH FROM (dp.last_updated - dp.created_at)) % 86400) / 3600),
                ' hours'
            ) AS duration
        FROM neump.dataproduct dp
        LEFT JOIN neump.department d
            ON dp.department = d.department_id
        WHERE dp.active = TRUE
    """

    conditions = []
    values = []
    idx = 1

    if name:
        conditions.append(f"dp.name ILIKE ${idx}")
        values.append(f"%{name}%")
        idx += 1

    if departments:
        conditions.append(f"d.department_name = ANY(${idx})")
        values.append(departments)
        idx += 1

    if statuses:
        conditions.append(f"dp.status = ANY(${idx})")
        values.append(statuses)
        idx += 1

    if conditions:
        query += " AND " + " AND ".join(conditions)

    query += " ORDER BY dp.last_updated DESC"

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

        row_dict["asset_id"] = (
            row_dict["asset_id"] or f"dataproduct_{row_dict['id']}"
        )

        result.append(row_dict)

    return result
