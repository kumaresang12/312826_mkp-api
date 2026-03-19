import graphene


class DeleteVectorConfigOutputSchema(graphene.ObjectType):
    success = graphene.Boolean()
    username = graphene.String()
    error_code = graphene.String()
    message = graphene.String()
