from graphene import ObjectType,Int,String

class SCMConfigOutputSchema(ObjectType):
    status_code = Int()
    status_message = String()
    data = String()

