import graphene
from graphene.types.generic import GenericScalar


class SyncMcpDataItem(graphene.ObjectType):
    mcpName = graphene.String()
    contributionId = graphene.String()
    catalogSynced = graphene.Boolean()
    wikiSynced = graphene.Boolean()
    secretSynced = graphene.Boolean()
    manifestSynced = graphene.Boolean()
    details = GenericScalar()


class SyncMcpDataPayload(graphene.ObjectType):
    mcps = graphene.List(SyncMcpDataItem)


class SyncMcpDataOutput(graphene.ObjectType):
    data = graphene.Field(SyncMcpDataPayload)
    statusCode = graphene.Int()
    statusMessage = graphene.String()
