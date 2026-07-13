import graphene

class ImageGenContributionResponseSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
