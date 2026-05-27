import graphene
from graphene import String, Int
from graphene.types.generic import GenericScalar

class StoredFileOutputSchema(graphene.ObjectType):
    status_code = Int()
    status_message = String()
    data = GenericScalar()
 