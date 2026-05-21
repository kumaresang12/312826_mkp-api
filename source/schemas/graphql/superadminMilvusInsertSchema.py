import graphene


class superadminMilvusInsertOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    message = graphene.String()
    collection_name = graphene.String()
    num_fields = graphene.Int()
    embedding_dimension = graphene.Int()

