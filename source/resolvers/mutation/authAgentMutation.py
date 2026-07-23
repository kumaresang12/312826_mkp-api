import graphene
from connector.database.postgresConnector import get_db_pool
import services.agentAuthenticationServicegraphql as service
from schemas.graphql.authAgentInputSchema import AgentAuthenticationCreateInput, AgentAuthenticationUpdateInput
from schemas.graphql.authAgentTypeSchema import AgentAuthenticationMutationResponseType

from services.auth.agent_contribution_authorization import check_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR

def prepare_input_data(input_data):
    result = {}

    for key, value in vars(input_data).items():
        if key.startswith("_") or value is None:
            continue

        result[key] = value

    return result

class CreateAgentAuthentication(graphene.Mutation):
    class Arguments:
        input = AgentAuthenticationCreateInput(required=True)

    Output = AgentAuthenticationMutationResponseType

    @check_roles_with_response(AgentAuthenticationMutationResponseType, ADMIN, CONTRIBUTOR, unauthorized_kwargs={"data":"User not authorized to perform the action"})  
    async def mutate(self, info, input):
        pool = await get_db_pool()
        try:
            input_data = prepare_input_data(input)
            auth_id = await service.create_agent_authentication(pool, dict(input_data))
            return AgentAuthenticationMutationResponseType(
                status_code=200,
                status_message="Success",
                data=f"Agent authentication created with ID {auth_id}"
            )


        except service.DuplicateAgentAuthenticationError as exc:
            return AgentAuthenticationMutationResponseType(
                status_code=409,
                status_message="Duplicate agent authentication",
                data=str(exc),
            )

        except ValueError as exc:
            return AgentAuthenticationMutationResponseType(
                status_code=400,
                status_message="Invalid request",
                data=str(exc),
            )

        except Exception as e:
            return AgentAuthenticationMutationResponseType(
                status_code=500,
                status_message="Failed to create Agent authentication ",
                data=f"Failed - {str(e)}"
            )


class UpdateAgentAuthentication(graphene.Mutation):
    class Arguments:
        agent_authentication_id = graphene.Int(required=True)
        input = AgentAuthenticationUpdateInput(required=True)

    Output = AgentAuthenticationMutationResponseType

    @check_roles_with_response(AgentAuthenticationMutationResponseType, ADMIN, CONTRIBUTOR, unauthorized_kwargs={"data":"User not authorized to perform the action"})
    async def mutate(self, info, agent_authentication_id, input):
        pool = await get_db_pool()
        try:
            input_data = prepare_input_data(input)
            updated = await service.update_agent_authentication(pool, agent_authentication_id, dict(input_data))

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

        except service.DuplicateAgentAuthenticationError as exc:
            return AgentAuthenticationMutationResponseType(
                status_code=409,
                status_message="Duplicate agent authentication",
                data=str(exc),
            )

        except ValueError as exc:
            return AgentAuthenticationMutationResponseType(
                status_code=400,
                status_message="Invalid request",
                data=str(exc),
            )

        except Exception as e:
            return AgentAuthenticationMutationResponseType(
                status_code=500,
                status_message="Failed to update Agent authentication for {agent_authentication_id}",
                data=f"Failed - {str(e)}"
            )


class DeleteAgentAuthentication(graphene.Mutation):
    class Arguments:
        agent_authentication_id = graphene.Int(required=True)

    Output = AgentAuthenticationMutationResponseType

    @check_roles_with_response(AgentAuthenticationMutationResponseType, ADMIN, unauthorized_kwargs={"data":"User not authorized to perform the action"})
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
