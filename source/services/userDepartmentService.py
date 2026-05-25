from asyncpg import Pool
import json


def normalize_department_ids(department_ids):
    """
    Removes duplicate department ids while preserving order.
    Example: [1, 2, 2, 3] -> [1, 2, 3]
    """
    if not department_ids:
        return []

    seen = set()
    unique_ids = []

    for department_id in department_ids:
        if department_id not in seen:
            seen.add(department_id)
            unique_ids.append(department_id)

    return unique_ids


async def get_departments_for_user(pool: Pool, user_id: int):
    """
    Returns only departments mapped to a user.
    Does not return user data.
    """
    async with pool.acquire() as connection:
        query = """
            SELECT
                d.department_id,
                d.department_name,
                d.description,
                d.is_active
            FROM neump.user_department_mapper udm
            INNER JOIN neump.department d
                ON udm.department_id = d.department_id
            WHERE udm.user_id = $1
              AND udm.is_active = TRUE
              AND d.is_active = TRUE
            ORDER BY d.department_name
        """

        rows = await connection.fetch(query, user_id)
        return [dict(row) for row in rows]


async def get_users_with_departments(pool: Pool):
    """
    Returns all active users with their mapped active departments.
    """
    async with pool.acquire() as connection:
        query = """
            SELECT
                u.user_id,
                u.kc_user_id,
                u.user_name,
                COALESCE(
                    jsonb_agg(
                        jsonb_build_object(
                            'department_id', d.department_id,
                            'department_name', d.department_name,
                            'description', d.description,
                            'is_active', d.is_active
                        )
                        ORDER BY d.department_name
                    ) FILTER (WHERE d.department_id IS NOT NULL),
                    '[]'::jsonb
                )::text AS departments
            FROM neump.users u
            LEFT JOIN neump.user_department_mapper udm
                ON u.user_id = udm.user_id
               AND udm.is_active = TRUE
            LEFT JOIN neump.department d
                ON udm.department_id = d.department_id
               AND d.is_active = TRUE
            WHERE u.is_active = TRUE
            GROUP BY
                u.user_id,
                u.kc_user_id,
                u.user_name
            ORDER BY u.user_id
        """

        rows = await connection.fetch(query)

        result = []
        for row in rows:
            departments = row["departments"]

            if isinstance(departments, str):
                departments = json.loads(departments)

            if departments is None:
                departments = []

            result.append({
                "user_id": row["user_id"],
                "kc_user_id": row["kc_user_id"],
                "user_name": row["user_name"],
                "departments": departments
            })

        return result

async def add_departments_to_user(pool: Pool, user_id: int, department_ids):
    """
    Adds one or more departments to a user.

    If mappings already exist and are active, they are ignored.
    If mappings exist but are inactive, they are reactivated.
    If mappings do not exist, they are inserted.
    """
    department_ids = normalize_department_ids(department_ids)

    if not department_ids:
        return {
            "added_count": 0,
            "reactivated_count": 0,
            "message": "No department IDs provided"
        }

    async with pool.acquire() as connection:
        async with connection.transaction():

            user_exists = await connection.fetchval(
                """
                SELECT EXISTS (
                    SELECT 1
                    FROM neump.users
                    WHERE user_id = $1
                      AND is_active = TRUE
                )
                """,
                user_id
            )

            if not user_exists:
                raise Exception(f"User with id {user_id} not found or inactive")

            valid_department_rows = await connection.fetch(
                """
                SELECT department_id
                FROM neump.department
                WHERE department_id = ANY($1::int[])
                  AND is_active = TRUE
                """,
                department_ids
            )

            valid_department_ids = [
                row["department_id"] for row in valid_department_rows
            ]

            invalid_department_ids = [
                department_id
                for department_id in department_ids
                if department_id not in valid_department_ids
            ]

            if invalid_department_ids:
                raise Exception(
                    f"Invalid or inactive department IDs: {invalid_department_ids}"
                )

            reactivated_rows = await connection.fetch(
                """
                UPDATE neump.user_department_mapper
                SET
                    is_active = TRUE,
                    updated_at = CURRENT_TIMESTAMP
                WHERE user_id = $1
                  AND department_id = ANY($2::int[])
                  AND is_active = FALSE
                RETURNING department_id
                """,
                user_id,
                department_ids
            )

            inserted_rows = await connection.fetch(
                """
                INSERT INTO neump.user_department_mapper (
                    user_id,
                    department_id,
                    is_active
                )
                SELECT
                    $1,
                    dept.dept_id,
                    TRUE
                FROM unnest($2::int[]) AS dept(dept_id)
                WHERE NOT EXISTS (
                    SELECT 1
                    FROM neump.user_department_mapper udm
                    WHERE udm.user_id = $1
                      AND udm.department_id = dept.dept_id
                )
                RETURNING department_id
                """,
                user_id,
                department_ids
            )

            added_ids = [row["department_id"] for row in inserted_rows]
            reactivated_ids = [row["department_id"] for row in reactivated_rows]

            return {
                "added_count": len(added_ids),
                "reactivated_count": len(reactivated_ids),
                "added_ids": added_ids,
                "reactivated_ids": reactivated_ids,
                "message": (
                    f"Added departments: {added_ids}, "
                    f"reactivated departments: {reactivated_ids}"
                )
            }


async def remove_departments_from_user(pool: Pool, user_id: int, department_ids):
    """
    Soft-removes one or more departments from a user by setting is_active = false.
    """
    department_ids = normalize_department_ids(department_ids)

    if not department_ids:
        return {
            "removed_count": 0,
            "message": "No department IDs provided"
        }

    async with pool.acquire() as connection:
        async with connection.transaction():

            rows = await connection.fetch(
                """
                UPDATE neump.user_department_mapper
                SET
                    is_active = FALSE,
                    updated_at = CURRENT_TIMESTAMP
                WHERE user_id = $1
                  AND department_id = ANY($2::int[])
                  AND is_active = TRUE
                RETURNING department_id
                """,
                user_id,
                department_ids
            )

            removed_ids = [row["department_id"] for row in rows]

            return {
                "removed_count": len(removed_ids),
                "removed_ids": removed_ids,
                "message": f"Removed departments: {removed_ids}"
            }
