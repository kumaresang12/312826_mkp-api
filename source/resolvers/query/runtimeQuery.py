import graphene
from connector.database.postgresConnector import get_db_pool
import services.runtimeServicegraphql as service

from schemas.graphql.runtimeTypeSchema import RuntimeListResponseType


class RuntimeQuery(graphene.ObjectType):

    fetch_runtimes = graphene.Field(RuntimeListResponseType)

    async def resolve_fetch_runtimes(self, info):

        pool = await get_db_pool()

        data = await service.get_all_runtimes(pool)

        return RuntimeListResponseType(
            status_code=200,
            status_message="Success",
            data=data
        )
