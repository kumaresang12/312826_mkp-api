import graphene


class DeploySourceCodeContributionResponseSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    route = graphene.String()
