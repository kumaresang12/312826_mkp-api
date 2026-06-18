import graphene


class SecretOutputSchema(graphene.ObjectType):
    success = graphene.Boolean()
    message = graphene.String()
    secret_name = graphene.String()
    data = graphene.JSONString()
