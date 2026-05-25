import graphene


class UserCreateInput(graphene.InputObjectType):
    kc_user_id = graphene.String(required=True)
    user_name = graphene.String(required=True)


class UserUpdateInput(graphene.InputObjectType):
    kc_user_id = graphene.String(required=True)
    user_name = graphene.String(required=True)
    is_active = graphene.Boolean(required=True)
