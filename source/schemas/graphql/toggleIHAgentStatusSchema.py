import graphene


class ToggleIHAgentStatusOutputSchema(graphene.ObjectType):
    status_code    = graphene.Int()
    status_message = graphene.String()
