import graphene


class MCPContributionStatusItem(graphene.ObjectType):
    id = graphene.Int()
    contribution_id = graphene.UUID()
    asset_id = graphene.String()
    name = graphene.String()
    mcp_type = graphene.String()
    version = graphene.String()
    publisher = graphene.String()
    status = graphene.String()
    published = graphene.Boolean()
    deployed = graphene.Boolean()
    updated_by = graphene.String()


class UpdateMcpContributionData(graphene.ObjectType):
    mcp_details = graphene.List(MCPContributionStatusItem)


class UpdateMcpContributionOutput(graphene.ObjectType):
    status = graphene.String()
    status_message = graphene.String()
    data = graphene.Field(UpdateMcpContributionData)
 