from graphene import String, Int, ObjectType

class CheckoutOutputSchema(ObjectType):
    status_code = Int()
    status_message = String()