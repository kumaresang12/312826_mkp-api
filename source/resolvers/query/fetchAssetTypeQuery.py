from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchAssetTypeSchema import AssetTypeOutputSchema, AssetType
from services.auth.graphql_auth import graphql_require_auth
from services.languageTranslationService import get_agents

async def fetch_asset_types(root,info, **kwargs):

    try:
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))
        query = """
            SELECT *, asset_type_name AS display_name FROM neump.asset_type WHERE is_active = TRUE ORDER BY asset_type_id
        """
        async with db_pool.acquire() as connection:
            records = await connection.fetch(query)
            asset_types = [
                {
                    "asset_type_id": r["asset_type_id"],
                    "asset_type_name": r["asset_type_name"],
                    "description": r["description"],
                    "is_active": r["is_active"],
                    "is_enabled": r["is_enabled"],
                    "image": r["image"],
                    "reference_table_name": r["reference_table_name"],
                    "label": r["label"],
                    "display_name": r["display_name"]
                }
                for r in records
            ]
            
        lang = kwargs.get("lang", "en-English")

        translating_fields = ["description", "display_name"]

        translated_data = await get_agents(asset_types, lang, translating_fields)

        asset_type_objects = [
            AssetType(
                asset_type_id=item["asset_type_id"],
                asset_type_name=item["asset_type_name"],
                description=item["description"],
                is_active=item["is_active"],
                is_enabled=item["is_enabled"],
                image=item["image"],
                reference_table_name=item["reference_table_name"],
                label=item["label"],
                display_name=item["display_name"]
            )
            for item in translated_data
        ]
        
        
        return AssetTypeOutputSchema(
            status_code=200,
            status_message="Success",
            data=asset_type_objects
        )
    except Exception as e:
        print(f"ERROR while Fetching Asset Type Data: {str(e)}") 
        return AssetTypeOutputSchema(
            status_code=500,
            status_message="Failed",
            data=[]
        )
