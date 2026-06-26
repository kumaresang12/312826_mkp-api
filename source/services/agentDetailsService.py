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

        result = []

        for row in rows:
            item = dict(row)

            if item.get("contribution_id"):
                item["contribution_id"] = str(item["contribution_id"])

            result.append(item)

        return result
