import graphene


class ActivateAgentContributionResponseSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    image = graphene.String()
    base_url = graphene.String()
    dns = graphene.String()
    ingress_path = graphene.String()
    invoke_path = graphene.String()
    port = graphene.Int()
