from graphene import ObjectType, Int, String

class ValidateTenantDetailsOutputSchema(ObjectType):
    status_code = Int()
    status_message = String()