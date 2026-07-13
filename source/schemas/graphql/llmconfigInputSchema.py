import graphene


class LlmConfigType(graphene.ObjectType):
    llm_id = graphene.Int()
    agent_orchestrator_name = graphene.String()
    provider = graphene.String()
    model = graphene.String()
    model_description = graphene.String()
    endpoint = graphene.String()
    token = graphene.String()


class LlmConfigCreateInput(graphene.InputObjectType):
    agent_orchestrator_name = graphene.String(required=True)
    provider = graphene.String(required=True)
    model = graphene.String(required=True)
    model_description = graphene.String()
    endpoint = graphene.String()
    token = graphene.String()
