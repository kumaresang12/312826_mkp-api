import graphene


class VectorConfigModel(graphene.ObjectType):
    vector_config_id = graphene.Int()
    vector_type = graphene.String()
    url = graphene.String()
    port = graphene.Int()
    username = graphene.String()
    password = graphene.String()
    is_active = graphene.Boolean()


class fetchVectorConfigOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.List(VectorConfigModel)
