import graphene


class UpdateDataProductContributionStatusOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    status_details = graphene.String()
    data_product_id = graphene.Int()
    contribution_status = graphene.String()
