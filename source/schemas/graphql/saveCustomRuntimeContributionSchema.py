import graphene


class SaveCustomRuntimeContributionResponseSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    save_runtime_status = graphene.String()
