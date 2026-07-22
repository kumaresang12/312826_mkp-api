import graphene
from graphene.types.generic import GenericScalar


class PluginContributionItemModel(graphene.ObjectType):
    id = graphene.Int()
    contribution_id = graphene.UUID()
    asset_id = graphene.String()
    name = graphene.String()
    plugin_type = graphene.String()
    version = graphene.String()
    contribution_status = graphene.String()
    repo_url = graphene.String()
    branch = graphene.String()
    merge_ref = graphene.String()
    duration = graphene.String()
    publisher = graphene.String()
    provider = graphene.String()
    department_name = graphene.String()
    published = graphene.Boolean()
    usage = GenericScalar()
    enabled_for_user = graphene.Boolean()


class FetchPluginContributionsOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.List(PluginContributionItemModel)
