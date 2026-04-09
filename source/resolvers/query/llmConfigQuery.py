import graphene
from connector.database.postgresConnector import get_db_pool
import services.llmconfigService as service
from schemas.graphql.llmconfigTypeSchema import LlmConfigListResponseType
from services.languageTranslationService import get_agents


class LlmConfigQuery(graphene.ObjectType):
    llm_configs = graphene.Field(LlmConfigListResponseType, lang=graphene.String())

    async def resolve_llm_configs(self, info, **kwargs):
        pool = await get_db_pool()
        try:
            data = await service.get_llm_config(pool)

            translating_fields = ["provider", "model_description"]
            translated_data = await get_agents(
                data,
                kwargs.get("lang", "en-English"),
                translating_fields
            )

            return LlmConfigListResponseType(
                status_code=200,
                status_message="Success",
                data=translated_data
            )

        except Exception as e:
            return LlmConfigListResponseType(
                status_code=500,
                status_message=f"Failed: {str(e)}",
                data=[]   # ✅ must be iterable
            )
