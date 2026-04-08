import graphene
from connector.database.postgresConnector import get_db_pool
import services.adminAgentServicegraphql as service
from schemas.graphql.adminAgentTypeSchema import AdminAgentResponseType, AdminAgentListResponseType


class AdminAgentQuery(graphene.ObjectType):
    admin_agents = graphene.Field(AdminAgentListResponseType)
    admin_agent = graphene.Field(
        AdminAgentResponseType,
        admin_agent_id=graphene.Int(required=True)
    )
    admin_agents_setting = graphene.Field(AdminAgentListResponseType)

    async def resolve_admin_agents(self, info):
        pool = await get_db_pool()
        data = await service.get_all_admin_agents(pool)

        return AdminAgentListResponseType(
            status_code=200,
            status_message="Success",
            data=data
        )
    async def resolve_admin_agents_setting(self, info):
        pool = await get_db_pool()
        data = await service.get_all_admin_agents_setting(pool)

        return AdminAgentListResponseType(
            status_code=200,
            status_message="Success",
            data=data
        )
    async def resolve_admin_agent(self, info, admin_agent_id):
        pool = await get_db_pool()
        agent = await service.get_admin_agent_by_id(pool, admin_agent_id)

        if not agent:
            return AdminAgentResponseType(
                status_code=404,
                status_message="Failed",
                data=f'Admin agent not found'
            )

        return AdminAgentResponseType(
            status_code=200,
            status_message="Success",
            data=agent
        )
