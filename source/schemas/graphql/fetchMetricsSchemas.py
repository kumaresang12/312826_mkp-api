from graphene import ObjectType, Int, String, List
from graphene.types.generic import GenericScalar

class FetchTenantsOutput(ObjectType):
    status_code = Int()
    status_message = String()
    data = List(GenericScalar)

class FetchMetricsOutput(ObjectType):
    status_code = Int()
    status_message = String()
    data = GenericScalar()
