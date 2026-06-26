import graphene


class ActivateSkillContributionResponseSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
