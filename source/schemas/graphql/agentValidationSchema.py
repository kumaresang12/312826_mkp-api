import graphene

class AgentValidationResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()  
    valid_agent = graphene.Boolean()