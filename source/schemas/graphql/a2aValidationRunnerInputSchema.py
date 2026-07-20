import graphene

class AgentInput(graphene.InputObjectType):
    asset_id = graphene.String()
    name = graphene.String()