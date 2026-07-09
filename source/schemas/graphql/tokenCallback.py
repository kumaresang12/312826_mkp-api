import graphene

class TokenCallbackResponseType(graphene.ObjectType):
    accessToken = graphene.String()
    refreshToken = graphene.String()
    expiresIn = graphene.Int()
    tokenType = graphene.String()