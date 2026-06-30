from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchIHRegisteredAssetsSchema import (
    FetchIHRegisteredAssetsOutputSchema,
    IHRegisteredAssetItem,
)


async def fetch_ih_registered_assets(root, info, **kwargs):
    """
    Returns all assets (Agents, MCPs, Skills) that have is_ih_registered = TRUE.
    Columns ih_agent_id, ih_installed_by, ih_installed_at, is_ih_active are
    read with COALESCE so the query works even before the migration adds them.
    """
    try:
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))

        async with db_pool.acquire() as conn:
            # Agents
            agent_rows = await conn.fetch(
                """
                SELECT
                    asset_id,
                    name,
                    'Agent'                                        AS asset_type,
                    COALESCE(ih_agent_id,    '')                  AS ih_agent_id,
                    COALESCE(ih_installed_by, created_by, '')     AS ih_installed_by,
                    COALESCE(ih_installed_at::text, updated_at::text, '') AS ih_installed_at,
                    COALESCE(is_ih_active, TRUE)                  AS is_ih_active
                FROM neump.agent
                WHERE is_ih_registered = TRUE
                ORDER BY updated_at DESC
                """
            )

            # MCPs
            mcp_rows = await conn.fetch(
                """
                SELECT
                    asset_id,
                    name,
                    'MCP'                                         AS asset_type,
                    COALESCE(ih_agent_id,    '')                  AS ih_agent_id,
                    COALESCE(ih_installed_by, updated_by, '')     AS ih_installed_by,
                    COALESCE(ih_installed_at::text, last_updated::text, '') AS ih_installed_at,
                    COALESCE(is_ih_active, TRUE)                  AS is_ih_active
                FROM neump.mcp
                WHERE is_ih_registered = TRUE
                ORDER BY last_updated DESC
                """
            )

            # Skills
            skill_rows = await conn.fetch(
                """
                SELECT
                    asset_id,
                    name,
                    'Skill'                                       AS asset_type,
                    COALESCE(ih_agent_id,    '')                  AS ih_agent_id,
                    COALESCE(ih_installed_by, updated_by, '')     AS ih_installed_by,
                    COALESCE(ih_installed_at::text, last_updated::text, '') AS ih_installed_at,
                    COALESCE(is_ih_active, TRUE)                  AS is_ih_active
                FROM neump.skill
                WHERE is_ih_registered = TRUE
                ORDER BY last_updated DESC
                """
            )

        items = [
            IHRegisteredAssetItem(
                asset_id=row["asset_id"],
                name=row["name"],
                asset_type=row["asset_type"],
                ih_agent_id=row["ih_agent_id"],
                ih_installed_by=row["ih_installed_by"],
                ih_installed_at=row["ih_installed_at"],
                is_ih_active=row["is_ih_active"],
            )
            for row in list(agent_rows) + list(mcp_rows) + list(skill_rows)
        ]

        return FetchIHRegisteredAssetsOutputSchema(
            status_code=200,
            status_message="Success",
            data=items,
        )

    except Exception as e:
        print(f"[fetchIHRegisteredAssets] Error: {e}")
        return FetchIHRegisteredAssetsOutputSchema(
            status_code=500,
            status_message=str(e),
            data=[],
        )


'''
query FetchIHRegisteredAssets {
    fetchIHRegisteredAssets {
        statusCode
        statusMessage
        data {
            assetId
            name
            assetType
            ihAgentId
            ihInstalledBy
            ihInstalledAt
            isIhActive
        }
    }
}
'''
