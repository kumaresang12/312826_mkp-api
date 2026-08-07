import graphene
from graphene.types.generic import GenericScalar


class FetchFederatedTenantAssetDetailsOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    catalog_data = graphene.List(GenericScalar)
    subcatalog_data = graphene.List(GenericScalar)
    agent_data = graphene.List(GenericScalar)
