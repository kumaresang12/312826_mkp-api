from graphene import ObjectType,Int,String, InputObjectType, Boolean, List


class SecretStoreValidationInput(InputObjectType):
    access_key = String(required=True)
    secret_key = String(required=True)
    region = String(required=True)
    kms_key_id = String(required=True)
    step_name = String(required=True)
    secret_name = String()


class ValidationResults(ObjectType):
    step_name = String()
    status_code = Int()
    status = String()
    message = String()
    secret_name = String()


class SaveSecretInput(InputObjectType):
    provider_type = String(required=True)
    region = String(required=True)
    access_key = String(required=True)
    secret_key = String(required=True)
    kms_key = String(required=True)
    config_mode = String(required=True)

class SaveSecretResponse(ObjectType):
    status_code = Int()
    status = String()
    message = String()


class SecretStoreModel(ObjectType):
    secret_store_id = Int()
    provider_type = String()
    region = String()
    is_active = Boolean()



class FetchPrefixSecretsResponse(ObjectType):
    status_code = String()
    status_message = String()
    data = List(SecretStoreModel)
