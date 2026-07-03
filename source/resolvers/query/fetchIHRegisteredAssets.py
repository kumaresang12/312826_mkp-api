from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchIHRegisteredAssetsSchema import (
    FetchIHRegisteredAssetsOutputSchema,
    IHRegisteredAssetItem,
)

_QUERY = """
    SELECT
        asset_id,
        asset_type,
        ih_installed_by,
        ih_installed_at,
        ih_installed_version,
        is_ih_active,
        uninstalled_at,
        uninstalled_by
    FROM neump.ih_asset_registry
"""


async def fetch_ih_registered_assets(root, info, asset_type=None, **kwargs):
    try:
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))

        normalized_type = (asset_type or "").strip()
        if normalized_type:
            query = _QUERY + " WHERE asset_type = $1 ORDER BY ih_installed_at DESC NULLS LAST"
            params = [normalized_type]
        else:
            query = _QUERY + " ORDER BY ih_installed_at DESC NULLS LAST"
            params = []

        async with db_pool.acquire() as conn:
            rows = await conn.fetch(query, *params)

        items = [
            IHRegisteredAssetItem(
                asset_id             = str(row["asset_id"]             or ""),
                name                 = "",
                asset_type           = str(row["asset_type"]           or ""),
                ih_installed_by      = str(row["ih_installed_by"]      or ""),
                ih_installed_at      = str(row["ih_installed_at"]      or ""),
                ih_installed_version = str(row["ih_installed_version"] or ""),
                current_version      = "",
                is_ih_active         = bool(
                    row["is_ih_active"] if row["is_ih_active"] is not None else True
                ),
                is_ih_registered     = False,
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
