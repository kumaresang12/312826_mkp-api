import graphene
from graphene.types.generic import GenericScalar


class McpContributionItemModel(graphene.ObjectType):
    id = graphene.Int()
    contribution_id = graphene.UUID()
    asset_id = graphene.String()
    name = graphene.String()
    mcp_type = graphene.String()
    version = graphene.String()
    contribution_status = graphene.String()
    merge_ref = graphene.String()
    duration = graphene.String()
    publisher = graphene.String()
    department_name = graphene.String()
    published = graphene.Boolean()
    deployed = graphene.Boolean()
    usage = GenericScalar()
    enabled_for_user = graphene.Boolean()


class FetchMcpContributionsOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.List(McpContributionItemModel)
 