import graphene
from graphene.types.generic import GenericScalar


class FetchAndInsertTenantAgentsDataOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    is_error = graphene.Boolean()
    data = GenericScalar()
    content = graphene.List(GenericScalar)
