from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchIHRegisteredAssetsSchema import (
    FetchIHRegisteredAssetsOutputSchema,
    IHRegisteredAssetItem,
)

_QUERY = """
    SELECT
        r.asset_id,
        r.asset_type,
        r.ih_installed_by,
        r.ih_installed_at,
        r.ih_installed_version,
        r.is_ih_active,
        r.uninstalled_at,
        r.uninstalled_by,
        CASE r.asset_type
            WHEN 'Agent' THEN a.name
            WHEN 'MCP'   THEN m.name
            WHEN 'Skill' THEN s.name
        END AS name,
        CASE r.asset_type
            WHEN 'Agent' THEN a.version
            WHEN 'MCP'   THEN m.version
            WHEN 'Skill' THEN s.version
        END AS current_version,
        CASE r.asset_type
            WHEN 'Agent' THEN a.is_ih_registered
            WHEN 'MCP'   THEN m.is_ih_registered
            WHEN 'Skill' THEN s.is_ih_registered
        END AS is_ih_registered
    FROM neump.ih_asset_registry r
    LEFT JOIN neump.agent a ON r.asset_id = a.asset_id AND r.asset_type = 'Agent'
    LEFT JOIN neump.mcp   m ON r.asset_id = m.asset_id AND r.asset_type = 'MCP'
    LEFT JOIN neump.skill s ON r.asset_id = s.asset_id AND r.asset_type = 'Skill'
"""


async def fetch_ih_registered_assets(root, info, asset_type=None, **kwargs):
    try:
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))

        normalized_type = (asset_type or "").strip()
        if normalized_type:
            query = _QUERY + " WHERE r.asset_type = $1 ORDER BY r.ih_installed_at DESC NULLS LAST"
            params = [normalized_type]
        else:
            query = _QUERY + " ORDER BY r.ih_installed_at DESC NULLS LAST"
            params = []

        async with db_pool.acquire() as conn:
            rows = await conn.fetch(query, *params)

        items = [
            IHRegisteredAssetItem(
                asset_id             = str(row["asset_id"]             or ""),
                name                 = str(row["name"]                 or ""),
                asset_type           = str(row["asset_type"]           or ""),
                ih_installed_by      = str(row["ih_installed_by"]      or ""),
                ih_installed_at      = str(row["ih_installed_at"]      or ""),
                ih_installed_version = str(row["ih_installed_version"] or ""),
                current_version      = str(row["current_version"]      or ""),
                is_ih_active         = bool(
                    row["is_ih_active"] if row["is_ih_active"] is not None else True
                ),
                is_ih_registered     = bool(
                    row["is_ih_registered"] if row["is_ih_registered"] is not None else False
                ),
                uninstalled_at       = str(row["uninstalled_at"] or ""),
                uninstalled_by       = str(row["uninstalled_by"] or ""),
            )
            for row in rows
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
