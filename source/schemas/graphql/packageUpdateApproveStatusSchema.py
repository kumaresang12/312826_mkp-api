import graphene

class PackageUpdateApproveStatusOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    status_details = graphene.String()
    contribution_id = graphene.String()
