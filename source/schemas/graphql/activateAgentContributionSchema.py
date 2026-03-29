import graphene


class ActivateAgentContributionResponseSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    route = graphene.String()
