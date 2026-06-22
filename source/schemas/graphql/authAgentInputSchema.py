import graphene

class AgentAuthenticationCreateInput(graphene.InputObjectType):
    agent_type = graphene.String(required=True)
    agent_id = graphene.Int()
    agent_name = graphene.String()
    auth_type = graphene.String(required=True)
    username = graphene.String()
    password = graphene.String()
    client_id = graphene.String()
    client_secret = graphene.String()
    token_endpoint = graphene.String()
    token = graphene.String()
    client_scope = graphene.String()
    headers = graphene.String()
    agentcard_endpoint = graphene.String()

class AgentAuthenticationUpdateInput(graphene.InputObjectType):
    auth_type = graphene.String()
    username = graphene.String()
    password = graphene.String()
    client_id = graphene.String()
    client_secret = graphene.String()
    token_endpoint = graphene.String()
    token = graphene.String()
    agent_id = graphene.Int()
    client_scope = graphene.String()
    headers = graphene.String()
    agentcard_endpoint = graphene.String()
