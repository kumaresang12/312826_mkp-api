import graphene


class DepartmentType(graphene.ObjectType):
    department_id = graphene.Int()
    department_name = graphene.String()
    description = graphene.String()
    is_active = graphene.Boolean()


class UserWithDepartmentsType(graphene.ObjectType):
    user_id = graphene.Int()
    kc_user_id = graphene.String()
    user_name = graphene.String()
    departments = graphene.List(DepartmentType)


class BaseResponse(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()


class DepartmentListResponseType(BaseResponse):
    data = graphene.List(DepartmentType)


class UserWithDepartmentsListResponseType(BaseResponse):
    data = graphene.List(UserWithDepartmentsType)


class UserDepartmentMutationResponseType(BaseResponse):
    data = graphene.String()
