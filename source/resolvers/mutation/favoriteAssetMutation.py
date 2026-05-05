from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.favoriteAssetSchema import FavoriteAssetResponse
from graphene import String, Mutation
from services.auth.check_kcrole_settings import check_roles_data_string
from services.auth.contibution_roles import REVIEWER, CONTRIBUTOR, ADMIN, USER

class InsertFavoriteAssetMutation(Mutation):
    class Arguments:
        enterprise_id = String(required=True)
        asset_id = String(required=True)

    Output = FavoriteAssetResponse

    @check_roles_data_string(FavoriteAssetResponse, USER, CONTRIBUTOR, REVIEWER, ADMIN)
    async def mutate(self, info, enterprise_id, asset_id):
        try:
            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            query = """
            INSERT INTO neump.favorites (enterprise_id, favorites_assets)
            VALUES ($1, ARRAY[$2])
            ON CONFLICT (enterprise_id)
            DO UPDATE
            SET favorites_assets =
                CASE
                    WHEN NOT $2 = ANY(neump.favorites.favorites_assets)
                    THEN array_append(neump.favorites.favorites_assets, $2)
                    ELSE neump.favorites.favorites_assets
                END
            """
            async with db_pool.acquire() as connection:
                await connection.execute(query, enterprise_id, asset_id)
            return FavoriteAssetResponse(
                status_code=200,
                status_message="success",
                data="Asset added to favorites"
            )

        except Exception as e:
            print(f"ERROR while Adding Favorite Asset: {str(e)}")
            return FavoriteAssetResponse(
                status_code=500,
                status_message="Failed",
                data="An unexpected error occurred while adding the asset."
            )
            
class RemoveFavoriteAssetMutation(Mutation):
    class Arguments:
        enterprise_id = String(required=True)
        asset_id = String(required=True)
    Output = FavoriteAssetResponse

    @check_roles_data_string(FavoriteAssetResponse, USER, CONTRIBUTOR, REVIEWER, ADMIN)
    async def mutate(self, info, enterprise_id, asset_id):
        try:
            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            query = """
            UPDATE neump.favorites
            SET favorites_assets = array_remove(favorites_assets, $2)
            WHERE enterprise_id = $1
            """
            async with db_pool.acquire() as connection:
                result = await connection.execute(query, enterprise_id, asset_id)
            if result == "UPDATE 0":
                return FavoriteAssetResponse(
                    status_code=404,
                    status_message="User not found",
                    data="No favorites exist for this enterprise"
                )
            return FavoriteAssetResponse(
                status_code=200,
                status_message="success",
                data="Asset removed from favorites"
            )

        except Exception as e:
            print(f"ERROR while Removing Favorite Asset: {str(e)}")
            return FavoriteAssetResponse(
                status_code=500,
                status_message="Failed",
                data="An unexpected error occurred while removing the asset."
            )
