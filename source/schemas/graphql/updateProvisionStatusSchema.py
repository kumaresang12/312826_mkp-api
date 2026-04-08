from graphene import Int, String, Boolean, List, ObjectType


class UpdateProvisionStatusOutputSchema(ObjectType):
    status_code = Int()
    status_message = String()
    data = String()

