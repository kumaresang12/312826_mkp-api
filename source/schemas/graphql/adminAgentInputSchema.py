import graphene


class AdminAgentType(graphene.ObjectType):
    admin_agent_id = graphene.Int()
    admin_agent_name = graphene.String()
    admin_agent_url = graphene.String()
    description = graphene.String()
    is_active = graphene.Boolean()
    is_mandatory = graphene.Boolean()


class AdminAgentCreateInput(graphene.InputObjectType):
    admin_agent_name = graphene.String(required=True)
    admin_agent_url = graphene.String()
    description = graphene.String()
    is_active = graphene.Boolean()
    is_mandatory = graphene.Boolean()


class AdminAgentUpdateInput(graphene.InputObjectType):
    is_active = graphene.Boolean(required=True)
