from asyncpg import Pool


async def get_all_admin_agents(pool: Pool):
    async with pool.acquire() as conn:
        rows = await conn.fetch("""
            SELECT admin_agent_id,
                   admin_agent_name,
                   admin_agent_url,
                   description,
                   is_active,
                   is_mandatory
            FROM neump.admin_agent
            WHERE is_active = TRUE
            ORDER BY admin_agent_id
        """)
        return [dict(row) for row in rows]

async def get_all_admin_agents_setting(pool: Pool):
    async with pool.acquire() as conn:
        rows = await conn.fetch("""
            SELECT admin_agent_id,
                   admin_agent_name,
                   admin_agent_url,
                   description,
                   is_active,
                   is_mandatory
            FROM neump.admin_agent
            ORDER BY admin_agent_id
        """)
        return [dict(row) for row in rows]
    
async def get_admin_agent_by_id(pool: Pool, admin_agent_id: int):
    async with pool.acquire() as conn:
        row = await conn.fetchrow("""
            SELECT admin_agent_id,
                   admin_agent_name,
                   admin_agent_url,
                   description,
                   is_active,
                   is_mandatory
            FROM neump.admin_agent
            WHERE admin_agent_id = $1
              AND is_active = TRUE
        """, admin_agent_id)

        return dict(row) if row else None


async def create_admin_agent(pool: Pool, data: dict):
    async with pool.acquire() as conn:
        return await conn.fetchval("""
            INSERT INTO neump.admin_agent
            (admin_agent_name, admin_agent_url, description, is_active, is_mandatory)
            VALUES ($1, $2, $3, $4, $5)
            RETURNING admin_agent_id
        """,
        data["admin_agent_name"],
        data.get("admin_agent_url"),
        data.get("description"),
        data.get("is_active", True),
        data.get("is_mandatory", False),
        )


async def update_admin_agent(pool: Pool, admin_agent_id: int, is_active: bool):
    async with pool.acquire() as conn:
        return await conn.fetchval("""
            UPDATE neump.admin_agent
            SET is_active = $1
            WHERE admin_agent_id = $2
            RETURNING admin_agent_id
        """, is_active, admin_agent_id)


async def delete_admin_agent(pool: Pool, admin_agent_id: int):
    async with pool.acquire() as conn:
        return await conn.execute(
            "DELETE FROM neump.admin_agent WHERE admin_agent_id = $1",
            admin_agent_id
        )
