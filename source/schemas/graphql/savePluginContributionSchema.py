import graphene


class SavePluginContributionOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    status_details = graphene.String()
    contribution_id = graphene.String()
    plugin_id = graphene.Int()
    repo_url = graphene.String()
    branch = graphene.String()
    final_manifest = graphene.JSONString()
