from asyncpg import Pool

async def get_active_agents(pool: Pool):
    async with pool.acquire() as conn:
        rows = await conn.fetch("""
            SELECT 
                
                a2a_compliant,
                mcp_compliant,
                has_ui,
                agentasmcp,
                contribution_id,
                asset_id
            FROM neump.get_agents()
        """)

        return [dict(row) for row in rows]
