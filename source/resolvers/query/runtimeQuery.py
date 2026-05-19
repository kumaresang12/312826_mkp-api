import graphene
from connector.database.postgresConnector import get_db_pool
import services.runtimeServicegraphql as service

from schemas.graphql.runtimeTypeSchema import RuntimeListResponseType
from services.languageTranslationService import get_agents
from services.auth.check_kcrole_settings import check_roles_data_list
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR, USER, REVIEWER


class RuntimeQuery(graphene.ObjectType):

    fetch_runtimes = graphene.Field(
        RuntimeListResponseType,
        lang=graphene.String()
    )

    @check_roles_data_list(RuntimeListResponseType, ADMIN, CONTRIBUTOR, USER, REVIEWER)
    async def resolve_fetch_runtimes(self, info, **kwargs):

        pool = await get_db_pool()

        data = await service.get_all_runtimes(pool)

        translating_fields = [
            "runtime_name",
            "description",
            "runtime_service",
            "cloud_provider",
            "namespace",
            "status"
        ]

        translated_data = await get_agents(
            data,
            kwargs.get("lang", "en-English"),
            translating_fields
        )

        return RuntimeListResponseType(
            status_code=200,
            status_message="Success",
            data=translated_data
        )
