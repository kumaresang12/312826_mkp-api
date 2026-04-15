from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchAgentsCountSchema import FetchAgentsCountResponseType

async def fetch_agents_count_query(root, info):
    try:
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))

        query = """ SELECT COUNT(*) FROM neump.agent """

        async with db_pool.acquire() as connection:
            result = await connection.fetchrow(query)

        return FetchAgentsCountResponseType(
            status_code=200,
            status_message="Success",
            count=result["count"] if result else 0,
        )

    except Exception as e:
        print(f"ERROR fetching agents count : {str(e)}")
        return FetchAgentsCountResponseType(
            status_code=500,
            status_message="Failed",
            count=0,
        )
