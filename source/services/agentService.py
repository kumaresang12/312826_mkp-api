from typing import Optional
from asyncpg import Pool
from schemas.agentTableSchema import AgentGet, AgentCreate

async def get_all_agents(pool: Pool):
    async with pool.acquire() as connection:
        query = """
            SELECT agent_id, name, description, contribution_id, is_active, is_global, is_publish
            FROM neump.agent
            WHERE is_active = TRUE
            AND is_global = TRUE
            AND is_publish = TRUE
            ORDER BY agent_id;
        """
        rows = await connection.fetch(query)
        return [
            AgentGet(
                agent_id=r["agent_id"],
                name=r["name"],
                description=r["description"],
                contribution_id=r["contribution_id"],
                is_active=r["is_active"],
                is_global=r["is_global"],
                is_publish=r["is_publish"]
            )
            for r in rows
        ]

async def is_agent_name_exists(pool: Pool, name: str) -> bool:
    async with pool.acquire() as connection:
        query = """
            SELECT 1
            FROM neump.agent
            WHERE LOWER(name) = LOWER($1)
            LIMIT 1;
        """
        return await connection.fetchval(query, name) is not None

async def create_agent(pool: Pool, agent: AgentCreate):
    async with pool.acquire() as connection:
        async with connection.transaction():

            if await is_agent_name_exists(pool, agent.name):
                return False, None, "Agent already exists"

            query = """
                INSERT INTO neump.agent (
                name, description,
                industry_type_id, is_global,
                agent_protocol,is_dependent, dependent_asset_id,
                repo_url, branch, is_standalone, agent_endpoint, provider,
                is_publish, is_active,
                contribution_id, is_a2a, created_by
                )
                VALUES (
                 $1,$2,$3,$4,$5,$6,$7,$8,$9,
                 $10,$11,$12,$13,$14,$15,$16,
                 $17
                )
                RETURNING agent_id
            """
            agent_id = await connection.fetchval(
                query,
                agent.name,
                agent.description,
                agent.industry_type_id,
                agent.is_global,
                agent.agent_protocol,
                agent.is_dependent,
                agent.dependent_asset_id,
                agent.repo_url,
                agent.branch,
                agent.is_standalone,
                agent.agent_endpoint,
                agent.provider,
                agent.is_publish,
                agent.is_active,
                agent.contribution_id,
                agent.is_a2a,
                agent.created_by
            )
            return True, agent_id, None

async def get_agent_by_id(pool: Pool, agent_id: int):
    async with pool.acquire() as connection:
        query = """
            SELECT agent_id, name, description, contribution_id, is_active, is_global, is_publish
            FROM neump.agent
            WHERE agent_id = $1
              AND is_active = TRUE
              AND is_global = TRUE
              AND is_publish = TRUE;
        """
        row = await connection.fetchrow(query, agent_id)
        return (
            AgentGet(
                agent_id=row["agent_id"],
                name=row["name"],
                description=row["description"],
                contribution_id=row["contribution_id"],
                is_active=row["is_active"],
                is_global=row["is_global"],
                is_publish=row["is_publish"]
            )
            if row
            else None
        )


async def update_agent(pool: Pool, agent_id: int, agent: AgentCreate):
    async with pool.acquire() as connection:
        async with connection.transaction():
            query = """
                UPDATE neump.agent
                SET name = $1,
                    validation_status = $2,
                    is_publish = $3
                WHERE agent_id = $4
            """
            return await connection.execute(
                query,
                agent.name,
                agent.validation_status,
                agent.is_publish,
                agent_id,
            )


async def delete_agent(pool: Pool, agent_id: int):
    async with pool.acquire() as connection:
        # Clean up IH registry before deleting the agent row
        # (trigger on neump.agent also handles this, but explicit cleanup is safer)
        await connection.execute(
            """
            DELETE FROM neump.ih_asset_registry
            WHERE asset_id = (SELECT asset_id FROM neump.agent WHERE agent_id = $1)
            """,
            agent_id,
        )
        query = "DELETE FROM neump.agent WHERE agent_id = $1"
        return await connection.execute(query, agent_id)
