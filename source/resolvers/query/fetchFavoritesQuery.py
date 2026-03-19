from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchFavoritesSchema import FetchUserAssetsOutput, UserAssetsModel 

async def fetch_user_assets(root, info, enterprise_id):
    try:
        db_pool = await get_db_pool()

        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))

        favorite_query = """ SELECT favorites_assets FROM neump.favorites WHERE enterprise_id = $1 """
        recentlyused_query = """ SELECT assets FROM neump.provision WHERE name = $1 """

        async with db_pool.acquire() as connection:
            favorite_record = await connection.fetchrow(favorite_query, enterprise_id)
            recentlyused_record = await connection.fetchrow(recentlyused_query, enterprise_id)

            favorite_assets = ([str(i) for i in favorite_record["favorites_assets"]] if favorite_record and favorite_record["favorites_assets"] else [])
            recentlyused_assets = ([str(i) for i in recentlyused_record["assets"]] if recentlyused_record and recentlyused_record["assets"] else [])
            
        data = UserAssetsModel(
            favorite_assets=favorite_assets,
            recentlyused_assets=recentlyused_assets
        )
        return FetchUserAssetsOutput(
            status_code=200,
            status_message="Success",
            data=data
        )

    except Exception as e:
        print(f"ERROR while Fetching User Assets: {str(e)}")
        return FetchUserAssetsOutput(
            status_code=500,
            status_message="Failed",
            data=None
        )
