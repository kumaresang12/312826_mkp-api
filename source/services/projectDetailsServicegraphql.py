from asyncpg import Pool


async def get_all_projects(pool: Pool):
    async with pool.acquire() as conn:
        rows = await conn.fetch("""
            SELECT
                project_id,
                project_name,
                project_description,
                project_owner,
                created_on,
                updated_on,
                created_by,
                updated_by,
                is_active,
                budget_allocated
            FROM neump.project_details
            WHERE is_active = TRUE
            ORDER BY project_id
        """)
        return [dict(row) for row in rows]


async def get_project_by_id(pool: Pool, project_id: int):
    async with pool.acquire() as conn:
        row = await conn.fetchrow("""
            SELECT
                project_id,
                project_name,
                project_description,
                project_owner,
                created_on,
                updated_on,
                created_by,
                updated_by,
                is_active,
                budget_allocated
            FROM neump.project_details
            WHERE project_id = $1
              AND is_active = TRUE
        """, project_id)

        return dict(row) if row else None


async def create_project(pool: Pool, data: dict):
    async with pool.acquire() as conn:
        return await conn.fetchval("""
            INSERT INTO neump.project_details
            (
                project_name,
                project_description,
                project_owner,
                created_on,
                updated_on,
                created_by,
                updated_by,
                is_active,
                budget_allocated
            )
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9)
            RETURNING project_id
        """,
        data["project_name"],
        data.get("project_description"),
        data.get("project_owner"),
        data.get("created_on"),
        data.get("updated_on"),
        data.get("created_by"),
        data.get("updated_by"),
        data.get("is_active", True),
        data.get("budget_allocated"),
        )


async def update_project(pool: Pool, project_id: int, data: dict):
    async with pool.acquire() as conn:
        return await conn.execute("""
            UPDATE neump.project_details
            SET project_name = $1,
                project_description = $2,
                project_owner = $3,
                created_on = $4,
                updated_on = $5,
                created_by = $6,
                updated_by = $7,
                is_active = $8,
                budget_allocated = $9
            WHERE project_id = $10
        """,
        data["project_name"],
        data.get("project_description"),
        data.get("project_owner"),
        data.get("created_on"),
        data.get("updated_on"),
        data.get("created_by"),
        data.get("updated_by"),
        data.get("is_active", True),
        data.get("budget_allocated"),
        project_id,
        )


async def delete_project(pool: Pool, project_id: int):
    async with pool.acquire() as conn:
        return await conn.execute(
            "DELETE FROM neump.project_details WHERE project_id = $1",
            project_id
        )
