import graphene
from graphene.types.generic import GenericScalar

class AgentAuthenticationType(graphene.ObjectType):
    agent_authentication_id = graphene.Int()
    agent_type = graphene.String()
    agent_id = graphene.Int()
    agent_name = graphene.String()
    auth_type = graphene.String()
    username = graphene.String()
    password = graphene.String()
    client_id = graphene.String()
    client_secret = graphene.String()
    client_scope = graphene.String()
    token_endpoint = graphene.String()
    token = graphene.String()
    headers = GenericScalar()
    agentcard_endpoint = graphene.String()
    created_at = graphene.DateTime()
    updated_at = graphene.DateTime()


class BaseResponse(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()


class AgentAuthenticationResponseType(BaseResponse):
    data = graphene.Field(AgentAuthenticationType)


class AgentAuthenticationListResponseType(BaseResponse):
    data = graphene.List(AgentAuthenticationType)


class AgentAuthenticationMutationResponseType(BaseResponse):
    data = graphene.String()
