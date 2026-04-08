import graphene


# Single LLM config type
class LlmConfigType(graphene.ObjectType):
    llm_id = graphene.Int()
    agent_orchestrator_name = graphene.String()
    provider = graphene.String()
    model = graphene.String()
    model_description = graphene.String()
    endpoint = graphene.String()
    token = graphene.String()


# Base response (same pattern as AdminAgent)
class BaseResponse(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()


# Response for single LLM config
class LlmConfigResponseType(BaseResponse):
    data = graphene.Field(LlmConfigType)


# Response for list of LLM configs
class LlmConfigListResponseType(BaseResponse):
    data = graphene.List(LlmConfigType)


# Response for mutations (create/update/delete)
class LlmConfigMutationResponseType(BaseResponse):
    data = graphene.String()
