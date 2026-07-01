import graphene


class AddDataProductManifestToObjectStoreOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    status_details = graphene.String()
    contribution_id = graphene.String()
    data_product_id = graphene.Int()
    final_manifest = graphene.JSONString()
