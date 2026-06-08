from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchAssetTypeSchema import AssetTypeOutputSchema, AssetType
from services.auth.graphql_auth import graphql_require_auth

async def fetch_asset_types(root,info):

    try:
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))
        query = """
            SELECT * FROM neump.asset_type WHERE is_active = TRUE ORDER BY asset_type_id
        """
        async with db_pool.acquire() as connection:
            records = await connection.fetch(query)
            asset_types = [AssetType(
                asset_type_id=r["asset_type_id"],
                asset_type_name=r["asset_type_name"],
                description=r["description"],
                is_active=r["is_active"],
                is_enabled=r["is_enabled"],
                image=r["image"],
                reference_table_name=r["reference_table_name"],
                label=r["label"]
            )
            for r in records
        ]
        return AssetTypeOutputSchema(
            status_code=200,
            status_message="Success",
            data=asset_types
        )
    except Exception as e:
        print(f"ERROR while Fetching Asset Type Data: {str(e)}") 
        return AssetTypeOutputSchema(
            status_code=500,
            status_message="Failed",
            data=[]
        )
