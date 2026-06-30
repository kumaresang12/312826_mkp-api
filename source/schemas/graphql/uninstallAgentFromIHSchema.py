import graphene


class UninstallAgentFromIHOutputSchema(graphene.ObjectType):
    status_code    = graphene.Int()
    status_message = graphene.String()
