import graphene


class SaveCustomRuntimeContributionResponseSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    runtime_name = graphene.String()
