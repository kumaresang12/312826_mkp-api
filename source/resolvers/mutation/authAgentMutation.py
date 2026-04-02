import graphene
from connector.database.postgresConnector import get_db_pool
import services.agentAuthenticationServicegraphql as service
from schemas.graphql.authAgentInputSchema import AgentAuthenticationCreateInput, AgentAuthenticationUpdateInput
from schemas.graphql.authAgentTypeSchema import AgentAuthenticationMutationResponseType


class CreateAgentAuthentication(graphene.Mutation):
    class Arguments:
        input = AgentAuthenticationCreateInput(required=True)

    Output = AgentAuthenticationMutationResponseType

    async def mutate(self, info, input):
        pool = await get_db_pool()
        auth_id = await service.create_agent_authentication(pool, dict(input))
        return AgentAuthenticationMutationResponseType(
            status_code=200,
            status_message="Success",
            data=f"Agent authentication created with ID {auth_id}"
        )


class UpdateAgentAuthentication(graphene.Mutation):
    class Arguments:
        agent_authentication_id = graphene.Int(required=True)
        input = AgentAuthenticationUpdateInput(required=True)

    Output = AgentAuthenticationMutationResponseType

    async def mutate(self, info, agent_authentication_id, input):
        pool = await get_db_pool()
        updated = await service.update_agent_authentication(pool, agent_authentication_id, dict(input))

        if not updated:
            return AgentAuthenticationMutationResponseType(
                status_code=404,
                status_message="Agent authentication not found",
                data=None
            )

        return AgentAuthenticationMutationResponseType(
            status_code=200,
            status_message="Success",
            data="Agent authentication updated successfully"
        )


class DeleteAgentAuthentication(graphene.Mutation):
    class Arguments:
        agent_authentication_id = graphene.Int(required=True)

    Output = AgentAuthenticationMutationResponseType

    async def mutate(self, info, agent_authentication_id):
        pool = await get_db_pool()
        result = await service.delete_agent_authentication(pool, agent_authentication_id)

        if result == "DELETE 0":
            return AgentAuthenticationMutationResponseType(
                status_code=404,
                status_message="Agent authentication not found",
                data=None
            )

        return AgentAuthenticationMutationResponseType(
            status_code=200,
            status_message="Success",
            data="Agent authentication deleted successfully"
        )


class AuthAgentMutation(graphene.ObjectType):
    create_agent_authentication = CreateAgentAuthentication.Field()
    update_agent_authentication = UpdateAgentAuthentication.Field()
    delete_agent_authentication = DeleteAgentAuthentication.Field()
