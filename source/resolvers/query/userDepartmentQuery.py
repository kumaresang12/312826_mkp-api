import graphene
from connector.database.postgresConnector import get_db_pool
import services.userDepartmentService as service
from schemas.graphql.userDepartmentTypeSchema import (
    DepartmentListResponseType,
    UserWithDepartmentsListResponseType
)
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR, USER, REVIEWER


class UserDepartmentQuery(graphene.ObjectType):
    fetch_departments_for_user = graphene.Field(
        DepartmentListResponseType,
        user_id=graphene.Int(required=True)
    )

    fetch_users_with_departments = graphene.Field(
        UserWithDepartmentsListResponseType
    )

    @require_roles_with_response(
        DepartmentListResponseType,
        ADMIN,
        CONTRIBUTOR,
        REVIEWER,
        USER
    )
    async def resolve_fetch_departments_for_user(self, info, user_id):
        pool = await get_db_pool()
        try:
            data = await service.get_departments_for_user(pool, user_id)

            return DepartmentListResponseType(
                status_code=200,
                status_message="Success",
                data=data
            )

        except Exception as e:
            return DepartmentListResponseType(
                status_code=500,
                status_message=f"Failed: {str(e)}",
                data=[]
            )

    @require_roles_with_response(
        UserWithDepartmentsListResponseType,
        ADMIN,
        CONTRIBUTOR,
        REVIEWER,
        USER
    )
    async def resolve_fetch_users_with_departments(self, info):
        pool = await get_db_pool()
        try:
            data = await service.get_users_with_departments(pool)

            return UserWithDepartmentsListResponseType(
                status_code=200,
                status_message="Success",
                data=data
            )

        except Exception as e:
            return UserWithDepartmentsListResponseType(
                status_code=500,
                status_message=f"Failed: {str(e)}",
                data=[]
            )
