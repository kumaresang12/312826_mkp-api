
import graphene
from connector.database.postgresConnector import get_db_pool
import services.agentAuthenticationServicegraphql as service
from schemas.graphql.authAgentTypeSchema import AgentAuthenticationResponseType, AgentAuthenticationListResponseType
from services.encryption.encryptionData import decrypt_key

from services.auth.agent_contribution_authorization import check_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR, REVIEWER

def decrypt_data(data):
    try:
        fields_to_decrypt = ["username", "password", "client_id", "client_secret", "token"]
        is_single = isinstance(data, dict)
        if is_single:
            data = [data]
        result = []
        for item in data:
            decrypted_item = dict(item)
            for field in decrypted_item:
                if field in fields_to_decrypt:
                    value = decrypted_item.get(field)
                    if value is not None and value!="":
                        decrypted_value, ok = decrypt_key(value)
                        if ok:
                            decrypted_item[field] = decrypted_value
                        else:
                            decrypted_item[field] = value                            
            result.append(decrypted_item)
        return result[0] if is_single else result
    except Exception as e:
        raise Exception(f"Error decrypting agent authentication data: {str(e)}") from e
    
class AuthAgentQuery(graphene.ObjectType):
    agent_authentications = graphene.Field(
        AgentAuthenticationListResponseType,
        agent_ids=graphene.List(graphene.Int)
    )
    agent_authentication = graphene.Field(
        AgentAuthenticationResponseType,
        agent_authentication_id=graphene.Int(required=True)
    )
    agent_authentication_by_agent_name = graphene.Field(
        AgentAuthenticationResponseType,
        agent_name=graphene.String(required=True)
    )

    @check_roles_with_response(AgentAuthenticationListResponseType, ADMIN, CONTRIBUTOR, unauthorized_kwargs={"data":[]})
    async def resolve_agent_authentications(self, info, agent_ids=None):
        pool = await get_db_pool()
        try:
            if agent_ids:
                encrypted_data = await service.get_agent_authentications_by_agent_ids(pool, agent_ids)
            else:
                encrypted_data = await service.get_all_agent_authentications(pool)
            decrypted_data = decrypt_data(encrypted_data) 
            return AgentAuthenticationListResponseType(
                status_code=200,
                status_message="Success",
                data=decrypted_data
            )
        except Exception as e:
            return AgentAuthenticationListResponseType(
                status_code=500,
                status_message="Failed to decrypt the agent_authentication data",
                data=[]
            )

    @check_roles_with_response(AgentAuthenticationResponseType, ADMIN, CONTRIBUTOR, unauthorized_kwargs={"data":{}})
    async def resolve_agent_authentication(self, info,agent_authentication_id):
        pool = await get_db_pool()
        try:
            auth = await service.get_agent_authentication_by_id(pool, agent_authentication_id)
            if not auth:
                return AgentAuthenticationResponseType(
                    status_code=404,
                    status_message="Failed",
                    data=f'Agent authentication not found'
                )
            decrypted_auth = decrypt_data(auth)
            return AgentAuthenticationResponseType(
                status_code=200,
                status_message="Success",
                data=decrypted_auth
            )
        except Exception as e:
            return AgentAuthenticationListResponseType(
                status_code=500,
                status_message="Failed to decrypt the agent_authentication data",
                data=[]
            )
    
    @check_roles_with_response(AgentAuthenticationResponseType, ADMIN, REVIEWER, unauthorized_kwargs={"data":{}})
    async def resolve_agent_authentication_by_agent_name(self, info, agent_name):
        pool = await get_db_pool()
        try:
            auth = await service.get_auth_by_agent_name(pool, agent_name)
            if not auth:
                return AgentAuthenticationResponseType(
                    status_code=404,
                    status_message="Failed",
                    data=f'Agent authentication not found'
                )
            decrypted_auth = decrypt_data(auth)
            return AgentAuthenticationResponseType(
                status_code=200,
                status_message="Success",
                data=decrypted_auth
            )
        except Exception as e:
            return AgentAuthenticationListResponseType(
                status_code=500,
                status_message="Failed to decrypt the agent_authentication data",
                data=[]
            )
