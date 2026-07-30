from graphene import String, Mutation
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.agentRunCountSchema import IncrementAgentRunCountResponseType
from services.auth.check_kcrole_settings import check_roles_data_none
from services.auth.contibution_roles import REVIEWER, CONTRIBUTOR, ADMIN, USER


class IncrementAgentRunCountMutation(Mutation):
    """Increments neump.agent.runagent_count by 1 for the given asset_id.

    Called whenever the "Run Agent" button is pressed. The frontend throttles
    calls to at most once per 5 seconds per agent, so this resolver does not
    need to de-duplicate rapid calls itself.
    """
    class Arguments:
        asset_id = String(required=True)

    Output = IncrementAgentRunCountResponseType

    @check_roles_data_none(IncrementAgentRunCountResponseType, USER, CONTRIBUTOR, REVIEWER, ADMIN)
    async def mutate(self, info, asset_id):
        try:
            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            query = """
                UPDATE neump.agent
                SET runagent_count = COALESCE(runagent_count, 0) + 1
                WHERE asset_id = $1
                RETURNING asset_id, runagent_count
            """
            async with db_pool.acquire() as connection:
                row = await connection.fetchrow(query, asset_id)

            if not row:
                return IncrementAgentRunCountResponseType(
                    status_code=404,
                    status_message="Agent not found",
                    data=None
                )

            return IncrementAgentRunCountResponseType(
                status_code=200,
                status_message="success",
                data={"asset_id": row["asset_id"], "runagent_count": row["runagent_count"]}
            )

        except Exception as e:
            print(f"ERROR while incrementing agent run count: {str(e)}")
            return IncrementAgentRunCountResponseType(
                status_code=500,
                status_message="Failed",
                data=str(e)
            )
