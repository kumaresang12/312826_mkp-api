import graphene
from graphene.types.generic import GenericScalar


class SaveMcpContributionInput(graphene.InputObjectType):
    name = graphene.String(required=True)
    mcp_type = graphene.String(required=True)
    version = graphene.String(required=True)
    publisher = graphene.String(required=False)
    department = graphene.Int(required=True)
    description = graphene.String(required=False)
    license = graphene.String(required=False)
    domain = graphene.List(graphene.Int, required=False)
    capabilities = graphene.List(graphene.String, required=False)
    integrations = graphene.List(graphene.String, required=False)
    catalog = graphene.List(graphene.Int, required=False)
    catalog_data = graphene.List(graphene.Int, required=False)
    runtime = graphene.String(required=False)
    updated_by = graphene.String(required=False)
    manifest = graphene.JSONString(required=True)


class MCPContributionItem(graphene.ObjectType):
    id = graphene.Int()
    contribution_id = graphene.UUID()
    asset_id = graphene.String()
    name = graphene.String()
    mcp_type = graphene.String()
    version = graphene.String()
    publisher = graphene.String()
    usage = GenericScalar()
    created_at = graphene.String()


class SaveMcpContributionData(graphene.ObjectType):
    mcp_details = graphene.List(MCPContributionItem)


class SaveMcpContributionOutput(graphene.ObjectType):
    status = graphene.String()
    status_message = graphene.String()
    data = graphene.Field(SaveMcpContributionData)
 