import graphene


class CreateVectorOutputSchema(graphene.ObjectType):
    success = graphene.Boolean()
    vector_config_id = graphene.Int()
    username = graphene.String()
    error_code = graphene.String()
    message = graphene.String()
