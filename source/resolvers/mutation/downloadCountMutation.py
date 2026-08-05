from graphene import String, Mutation
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.downloadCountSchema import IncrementDownloadCountResponseType
from services.auth.check_kcrole_settings import check_roles_data_none
from services.auth.contibution_roles import REVIEWER, CONTRIBUTOR, ADMIN, USER

# Maps asset_type to its DB table; extend this dict for future asset types
ASSET_TABLE_MAP = {
    "plugin": "neump.plugin",
    "skill": "neump.skill",
}


class IncrementDownloadCountMutation(Mutation):
    """Increments download_count by 1 for the given asset_id and asset_type."""

    class Arguments:
        asset_id = String(required=True)
        asset_type = String(required=True)  # "plugin" or "skill"

    Output = IncrementDownloadCountResponseType

    @check_roles_data_none(IncrementDownloadCountResponseType, USER, CONTRIBUTOR, REVIEWER, ADMIN)
    async def mutate(self, info, asset_id, asset_type):
        table = ASSET_TABLE_MAP.get(asset_type.strip().lower())
        if not table:
            return IncrementDownloadCountResponseType(
                status_code=400,
                status_message=f"Invalid asset_type '{asset_type}'. Must be 'plugin' or 'skill'.",
                data=None
            )

        try:
            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            query = f"""
                UPDATE {table}
                SET download_count = COALESCE(download_count, 0) + 1
                WHERE asset_id = $1
                RETURNING asset_id, download_count
            """
            async with db_pool.acquire() as connection:
                row = await connection.fetchrow(query, asset_id)

            if not row:
                return IncrementDownloadCountResponseType(
                    status_code=404,
                    status_message=f"{asset_type.capitalize()} not found",
                    data=None
                )

            return IncrementDownloadCountResponseType(
                status_code=200,
                status_message="success",
                data={"asset_id": row["asset_id"], "download_count": row["download_count"]}
            )

        except Exception as e:
            print(f"ERROR while incrementing {asset_type} download count: {str(e)}")
            return IncrementDownloadCountResponseType(
                status_code=500,
                status_message="Failed",
                data=str(e)
            )