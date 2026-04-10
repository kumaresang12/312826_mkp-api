import graphene
from connector.database.postgresConnector import get_db_pool
import services.agentAuthenticationServicegraphql as service
from schemas.graphql.authAgentInputSchema import AgentAuthenticationCreateInput, AgentAuthenticationUpdateInput
from schemas.graphql.authAgentTypeSchema import AgentAuthenticationMutationResponseType
from services.encryption.encryptionData import encrypt_key


# agent_type = graphene.String(required=True)
# agent_id = graphene.Int()
# agent_name = graphene.String()
# auth_type = graphene.String(required=True)
# username = graphene.String()
# password = graphene.String()
# client_id = graphene.String()
# client_secret = graphene.String()
# token_endpoint = graphene.String()
# token = graphene.String()

def encrypt_data(input_data):
    try:
        print("the input data is", input_data)
        fields_to_encrypt = ["username", "password", "client_id", "client_secret", "token"]
        for field in fields_to_encrypt:
            value  = getattr(input_data, field, None)
            if value is not None and value!="":
                encrypted_data, ok = encrypt_key(value)
                if not ok:
                    raise Exception(f"Encryption failed for field {field}")
                setattr(input_data, field, encrypted_data)
        return input_data
    except Exception as e:
        raise Exception(f"Error encrypting agent authentication data: {str(e)}")
class CreateAgentAuthentication(graphene.Mutation):
    class Arguments:
        input = AgentAuthenticationCreateInput(required=True)

    Output = AgentAuthenticationMutationResponseType
        
    async def mutate(self, info, input):
        pool = await get_db_pool()
        try:
            input_data = encrypt_data(input)
            auth_id = await service.create_agent_authentication(pool, dict(input_data))
            return AgentAuthenticationMutationResponseType(
                status_code=200,
                status_message="Success",
                data=f"Agent authentication created with ID {auth_id}"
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

    async def mutate(self, info, agent_authentication_id, input):
        pool = await get_db_pool()
        try:
            input_data = encrypt_data(input)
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
