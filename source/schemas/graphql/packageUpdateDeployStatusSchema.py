import graphene

class PackageUpdateDeployStatusOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    status_details = graphene.String()
    contribution_id = graphene.String()
    agent_id = graphene.Int()
    deployed = graphene.Boolean()
    updated_at = graphene.String()
