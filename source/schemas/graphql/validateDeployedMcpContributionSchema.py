import graphene
from graphene.types.generic import GenericScalar


class McpConnectToolItem(graphene.ObjectType):
    name = graphene.String()
    description = graphene.String()
    input_schema = GenericScalar()
    output_schema = GenericScalar()


class McpConnectContributionData(graphene.ObjectType):
    tool_details = graphene.List(McpConnectToolItem)


class ValidateDeployedMcpContributionOutput(graphene.ObjectType):
    status = graphene.String()
    status_message = graphene.String()
    data = graphene.Field(McpConnectContributionData)
 