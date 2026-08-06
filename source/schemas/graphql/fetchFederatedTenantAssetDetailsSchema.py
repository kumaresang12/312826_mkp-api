import graphene
from graphene.types.generic import GenericScalar


class FetchFederatedTenantAssetDetailsOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    catalogdata = graphene.List(GenericScalar)
    subcatalogdata = graphene.List(GenericScalar)
    Agentdata = graphene.List(GenericScalar)
