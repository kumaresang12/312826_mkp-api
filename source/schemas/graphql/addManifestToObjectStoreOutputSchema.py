import graphene

class AddManifestToObjectStoreOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    status_details = graphene.String()
    contribution_id = graphene.String()
    agent_id = graphene.Int()
    final_manifest = graphene.JSONString()