from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.agentRunCountSchema import FetchAgentRunCountsResponseType
from services.auth.check_kcrole_settings import check_roles_data_list
from services.auth.contibution_roles import REVIEWER, CONTRIBUTOR, ADMIN, USER


@check_roles_data_list(FetchAgentRunCountsResponseType, USER, CONTRIBUTOR, REVIEWER, ADMIN)
async def fetch_agent_run_counts(root, info, **kwargs):
    """Returns [{asset_id, runagent_count}, ...] for the given asset_ids
    (or for every agent when asset_ids is omitted) — used to render the run
    count on the marketplace landing page on load."""
    try:
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))

        asset_ids = kwargs.get("asset_ids")
        if isinstance(asset_ids, (list, tuple)):
            asset_ids = [str(v).strip() for v in asset_ids if v is not None and str(v).strip()]
        else:
            asset_ids = None

        if asset_ids:
            query = "SELECT asset_id, runagent_count FROM neump.agent WHERE asset_id = ANY($1::text[])"
            async with db_pool.acquire() as connection:
                rows = await connection.fetch(query, asset_ids)
        else:
            query = "SELECT asset_id, runagent_count FROM neump.agent"
            async with db_pool.acquire() as connection:
                rows = await connection.fetch(query)

        data = [
            {"asset_id": row["asset_id"], "runagent_count": row["runagent_count"] or 0}
            for row in rows
        ]

        return FetchAgentRunCountsResponseType(
            status_code=200,
            status_message="success",
            data=data
        )

    except Exception as e:
        print(f"ERROR while fetching agent run counts: {str(e)}")
        return FetchAgentRunCountsResponseType(
            status_code=500,
            status_message="Failed",
            data=[]
        )
