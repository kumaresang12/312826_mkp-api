import graphene
from graphene.types.generic import GenericScalar


class McpConnectContributionInput(graphene.InputObjectType):
    mcp_name = graphene.String(required=True)
    url = graphene.String(required=True)
    transport = graphene.String(required=True)
    authentication_type = graphene.String(required=True)
    auth_details = GenericScalar(required=False)


class MCPToolItem(graphene.ObjectType):
    name = graphene.String()
    title = graphene.String()
    description = graphene.String()
    meta = GenericScalar()


class McpConnectContributionData(graphene.ObjectType):
    tool_details = graphene.List(MCPToolItem)


class McpConnectContributionOutput(graphene.ObjectType):
    status = graphene.String()
    status_message = graphene.String()
    data = graphene.Field(McpConnectContributionData)
