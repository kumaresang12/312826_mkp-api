from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchFavoritesSchema import FetchUserAssetsOutput, UserAssetsModel
from resolvers.query.fetchAgentsQuery import fetch_agents_query

async def fetch_user_assets(root, info, enterprise_id, lang):
    try:
        db_pool = await get_db_pool()

        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))

        favorite_query = """ SELECT favorites_assets FROM neump.favorites WHERE enterprise_id = $1 """
        recentlyused_query = """ SELECT assets FROM neump.provision WHERE name = $1 """

        async with db_pool.acquire() as connection:
            favorite_record = await connection.fetchrow(favorite_query, enterprise_id)
            recentlyused_record = await connection.fetchrow(recentlyused_query, enterprise_id)

            favorite_asset_ids = ([str(i) for i in favorite_record["favorites_assets"]] if favorite_record and favorite_record["favorites_assets"] else [])
            recentlyused_asset_ids = ([str(i) for i in recentlyused_record["assets"]][:3] if recentlyused_record and recentlyused_record["assets"] else [])

        # Call fetch_agents_query to get full agent data for favorite assets
        if favorite_asset_ids:
            favorite_agents_response = await fetch_agents_query(root, info, asset_ids=favorite_asset_ids, lang=lang)
            favorite_assets = favorite_agents_response.data if favorite_agents_response.data else []
        else:
            favorite_assets = []

        # Call fetch_agents_query to get full agent data for recentlyused assets
        if recentlyused_asset_ids:
            recentlyused_agents_response = await fetch_agents_query(root, info, asset_ids=recentlyused_asset_ids, lang=lang)
            recentlyused_assets = recentlyused_agents_response.data if recentlyused_agents_response.data else []
        else:
            recentlyused_assets = []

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

