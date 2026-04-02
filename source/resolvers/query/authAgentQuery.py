import graphene
from connector.database.postgresConnector import get_db_pool
import services.agentAuthenticationServicegraphql as service
from schemas.graphql.authAgentTypeSchema import AgentAuthenticationResponseType, AgentAuthenticationListResponseType


class AuthAgentQuery(graphene.ObjectType):
    agent_authentications = graphene.Field(AgentAuthenticationListResponseType)
    agent_authentication = graphene.Field(
        AgentAuthenticationResponseType,
        agent_authentication_id=graphene.Int(required=True)
    )

    async def resolve_agent_authentications(self, info):
        pool = await get_db_pool()
        data = await service.get_all_agent_authentications(pool)

        return AgentAuthenticationListResponseType(
            status_code=200,
            status_message="Success",
            data=data
        )

    async def resolve_agent_authentication(self, info, agent_authentication_id):
        pool = await get_db_pool()
        auth = await service.get_agent_authentication_by_id(pool, agent_authentication_id)

        if not auth:
            return AgentAuthenticationResponseType(
                status_code=404,
                status_message="Failed",
                data=f'Agent authentication not found'
            )

        return AgentAuthenticationResponseType(
            status_code=200,
            status_message="Success",
            data=auth
        )
