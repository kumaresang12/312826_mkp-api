from graphene import ObjectType,Int,String, InputObjectType, Boolean, List


class ObjectStorageInput(InputObjectType):
    storage_type = String()
    access_key = String()
    secret_key = String()
    region = String()
    bucket_name = String()
    step_name = String()                


class ObjectStoreConfigOutputSchema(ObjectType):
    status_code = Int()
    status_message = String()
    data = String()


class ObjectStoreModel(ObjectType):
    object_storage_id = Int()
    storage_type = String()
    bucket_name = String()
    region = String()
    is_active = Boolean()


class FetchObjectStoreOutputSchema(ObjectType):
    status_code = Int()
    status_message = String()
    data = List(ObjectStoreModel)

