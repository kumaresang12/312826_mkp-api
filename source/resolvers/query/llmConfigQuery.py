import graphene
from connector.database.postgresConnector import get_db_pool
import services.llmconfigServicegraphql as service
from schemas.graphql.llmconfigTypeSchema import LlmConfigListResponseType


class LlmConfigQuery(graphene.ObjectType):
    llm_configs = graphene.Field(LlmConfigListResponseType)

    async def resolve_llm_configs(self, info):
        pool = await get_db_pool()
        data = await service.get_all_llm_configs(pool)

        return LlmConfigListResponseType(
            status_code=200,
            status_message="Success",
            data=data
        )
