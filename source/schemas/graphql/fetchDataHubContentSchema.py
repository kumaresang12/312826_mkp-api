import graphene
from graphene import String, Int
from graphene.types.generic import GenericScalar

class StoredFileOutputSchema(graphene.ObjectType):
    statusCode = Int()
    statusMessage = String()
    data = GenericScalar()
 