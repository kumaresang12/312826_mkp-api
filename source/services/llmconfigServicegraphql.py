from asyncpg import Pool


async def get_all_llm_configs(pool: Pool):
    async with pool.acquire() as conn:
        rows = await conn.fetch("""
            SELECT llm_id,
                   agent_orchestrator_name,
                   provider,
                   model,
                   model_description,
                   endpoint,
                   token
            FROM neump.llm_config
            ORDER BY llm_id
        """)
        return [dict(row) for row in rows]


async def create_llm_config(pool: Pool, data: dict):
    async with pool.acquire() as conn:
        await conn.execute("""
            INSERT INTO neump.llm_config
            (agent_orchestrator_name, provider, model, model_description, endpoint, token)
            VALUES ($1, $2, $3, $4, $5, $6)
        """,
        data["agent_orchestrator_name"],
        data["provider"],
        data["model"],
        data.get("model_description"),
        data.get("endpoint"),
        data.get("token"),
        )


async def update_llm_config(pool: Pool, llm_id: int, data: dict):
    async with pool.acquire() as conn:
        return await conn.execute("""
            UPDATE neump.llm_config
            SET agent_orchestrator_name = $1,
                provider = $2,
                model = $3,
                model_description = $4,
                endpoint = $5,
                token = $6
            WHERE llm_id = $7
        """,
        data["agent_orchestrator_name"],
        data["provider"],
        data["model"],
        data.get("model_description"),
        data.get("endpoint"),
        data.get("token"),
        llm_id
        )


async def delete_llm_config(pool: Pool, llm_id: int):
    async with pool.acquire() as conn:
        return await conn.execute(
            "DELETE FROM neump.llm_config WHERE llm_id = $1",
            llm_id
        )
