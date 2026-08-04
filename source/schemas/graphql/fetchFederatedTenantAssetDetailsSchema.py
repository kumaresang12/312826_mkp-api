import graphene
from graphene.types.generic import GenericScalar


class FetchFederatedTenantAssetDetailsOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    summary = GenericScalar()
    agents = graphene.List(GenericScalar)
    catalogs = graphene.List(GenericScalar)
    subcatalogs = graphene.List(GenericScalar)
    agent_authentications = graphene.List(GenericScalar)
