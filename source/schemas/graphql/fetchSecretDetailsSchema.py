import graphene


class SecretOutputSchema(graphene.ObjectType):
    success = graphene.Boolean()
    message = graphene.String()
    data = graphene.JSONString()
