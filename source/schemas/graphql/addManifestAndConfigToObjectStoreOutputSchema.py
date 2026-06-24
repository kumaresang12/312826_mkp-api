import graphene

class AddManifestAndConfigToObjectStoreOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    status_details = graphene.String()
    contribution_id = graphene.String()
    agent_id = graphene.Int()

    final_manifest = graphene.JSONString()
    final_config = graphene.JSONString()