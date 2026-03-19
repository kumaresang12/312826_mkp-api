import graphene

class ObjectStorageConfigModel(graphene.ObjectType):
    object_storage_id = graphene.Int()
    storage_type = graphene.String()
    bucket_name = graphene.String()
    region = graphene.String()
    access_key = graphene.String()
    secret_key = graphene.String()
    is_active = graphene.Boolean()