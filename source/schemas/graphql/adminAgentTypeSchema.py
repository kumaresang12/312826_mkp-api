import graphene

# Single admin agent type
class AdminAgentType(graphene.ObjectType):
    admin_agent_id = graphene.Int()
    admin_agent_name = graphene.String()
    admin_agent_url = graphene.String()
    description = graphene.String()
    is_active = graphene.Boolean()
    is_mandatory = graphene.Boolean()


# Base response to inherit from
class BaseResponse(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()


# Response for single admin agent
class AdminAgentResponseType(BaseResponse):
    data = graphene.Field(AdminAgentType)


# Response for list of admin agents
class AdminAgentListResponseType(BaseResponse):
    data = graphene.List(AdminAgentType)


# Response for mutations (create/update/delete)
class AdminAgentMutationResponseType(BaseResponse):
    data = graphene.String()
