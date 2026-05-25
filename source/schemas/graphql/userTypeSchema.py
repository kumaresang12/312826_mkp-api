import graphene


class UserType(graphene.ObjectType):
    user_id = graphene.Int()
    kc_user_id = graphene.String()
    user_name = graphene.String()
    is_active = graphene.Boolean()
    created_at = graphene.DateTime()
    updated_at = graphene.DateTime()


class BaseResponse(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()


class UserResponseType(BaseResponse):
    data = graphene.Field(UserType)


class UserListResponseType(BaseResponse):
    data = graphene.List(UserType)


class UserMutationResponseType(BaseResponse):
    data = graphene.String()
