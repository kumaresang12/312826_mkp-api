import graphene

class LoginDetailsType(graphene.ObjectType):
    user = graphene.String()
    email = graphene.String()
    roles = graphene.List(graphene.String)
    groups = graphene.List(graphene.String)
