import graphene
from graphene.types.generic import GenericScalar


class FetchTenantAssetCountOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    tenant_name = graphene.String()
    grand_total = GenericScalar()
    catalogs = graphene.List(GenericScalar)
