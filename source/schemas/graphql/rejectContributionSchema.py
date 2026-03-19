import graphene


class RejectContributionOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    status_details = graphene.String()
