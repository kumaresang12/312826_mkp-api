from typing import Optional
from asyncpg import Pool
from schemas.admin_agent import AdminAgentGet, AdminAgentCreate

async def get_all_admin_agents(pool: Pool):
    async with pool.acquire() as connection:
        query = """
            SELECT admin_agent_id, admin_agent_name, admin_agent_url,description, is_active
            FROM neump.admin_agent
            WHERE is_active = TRUE
            ORDER BY admin_agent_id
        """
        rows = await connection.fetch(query)
        return [
            AdminAgentGet(
                admin_agent_id=r["admin_agent_id"],
                admin_agent_name=r["admin_agent_name"],
                admin_agent_url=r["admin_agent_url"],
                description=r["description"],
                is_active=r["is_active"],
            )
            for r in rows
        ]

async def get_all_admin_agents_setting(pool: Pool):
    async with pool.acquire() as connection:
        query = """
            SELECT admin_agent_id, admin_agent_name, admin_agent_url,description, is_active
            FROM neump.admin_agent
            ORDER BY admin_agent_id
        """
        rows = await connection.fetch(query)
        return [
            AdminAgentGet(
                admin_agent_id=r["admin_agent_id"],
                admin_agent_name=r["admin_agent_name"],
                admin_agent_url=r["admin_agent_url"],
                description=r["description"],
                is_active=r["is_active"],
            )
            for r in rows
        ]

async def create_admin_agent(pool: Pool, agent: AdminAgentCreate):
    async with pool.acquire() as connection:
        async with connection.transaction():
            query = """
                INSERT INTO neump.admin_agent
                (admin_agent_name, admin_agent_url, description, is_active)
                VALUES ($1, $2, $3, $4)
                RETURNING admin_agent_id
            """
            return await connection.fetchval(
                query,
                agent.admin_agent_name,
                agent.admin_agent_url,
                agent.description,
                agent.is_active,
            )


async def get_admin_agent_by_id(pool: Pool, admin_agent_id: int):
    async with pool.acquire() as connection:
        query = """
            SELECT admin_agent_id, admin_agent_name, admin_agent_url,description, is_active
            FROM neump.admin_agent
            WHERE admin_agent_id = $1
              AND is_active = TRUE
        """
        row = await connection.fetchrow(query, admin_agent_id)
        return (
            AdminAgentGet(
                admin_agent_id=row["admin_agent_id"],
                admin_agent_name=row["admin_agent_name"],
                admin_agent_url=row["admin_agent_url"],
                description=row["description"],
                is_active=row["is_active"],
            )
            if row
            else None
        )


async def update_admin_agent(pool: Pool, admin_agent_id: int, is_active: bool):
    async with pool.acquire() as connection:
        async with connection.transaction():
            query = """
               UPDATE neump.admin_agent
               SET is_active = $1
               WHERE admin_agent_id = $2
               RETURNING admin_agent_id
            """
            return await connection.fetchval(query, is_active, admin_agent_id)


async def delete_admin_agent(pool: Pool, admin_agent_id: int):
    async with pool.acquire() as connection:
        query = "DELETE FROM neump.admin_agent WHERE admin_agent_id = $1"
        return await connection.execute(query, admin_agent_id)
