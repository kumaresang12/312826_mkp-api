import graphene
from connector.database.postgresConnector import get_db_pool
import services.agentServicegraphql as service
from schemas.graphql.agentInputSchema import AgentCreateInput
from schemas.graphql.agentTypeSchema import AgentMutationResponseType

from services.auth.agent_contribution_authorization import check_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR

class AddAgent(graphene.Mutation):
    class Arguments:
        input = AgentCreateInput(required=True)

    Output = AgentMutationResponseType

    @check_roles_with_response(AgentMutationResponseType, ADMIN, CONTRIBUTOR, unauthorized_kwargs={"data":"User not authorized to perform the action"})
    async def mutate(self, info, input):
        pool = await get_db_pool()
        agent_id = await service.create_agent(pool, dict(input))

        return AgentMutationResponseType(
            status_code=200,
            status_message="Success",
            data=f"Agent created with ID {agent_id}"
        )


class AgentMutation(graphene.ObjectType):
    add_agent = AddAgent.Field()
