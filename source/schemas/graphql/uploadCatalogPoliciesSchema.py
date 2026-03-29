import graphene


class UploadCatalogPoliciesOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    status_details = graphene.String()
    upload_status = graphene.String()
 