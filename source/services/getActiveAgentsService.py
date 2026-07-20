from asyncpg import Pool
async def get_active_agents(pool: Pool, asset_id=None, name=None):
    async with pool.acquire() as conn:
        rows = await conn.fetch("""
            SELECT
                a2a_compliant,
                mcp_compliant,
                has_ui,
                agentasmcp,
                contribution_id,
                asset_id,
                name
            FROM neump.get_agents()
        """)
        
        result = []
        for row in rows:
            item = dict(row)
            if item.get("contribution_id"):
                item["contribution_id"] = str(item["contribution_id"])
            if asset_id and str(item.get("asset_id")) != str(asset_id):
                continue
            if name and str(item.get("name", "")).lower() != str(name).lower():
                continue
            if not item.get("a2a_compliant"):
                continue
            result.append(item)
        return result