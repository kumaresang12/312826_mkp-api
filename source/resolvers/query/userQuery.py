import graphene
from connector.database.postgresConnector import get_db_pool
import services.userService as service
from schemas.graphql.userTypeSchema import UserListResponseType, UserResponseType
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR, REVIEWER


class UserQuery(graphene.ObjectType):
    fetch_users = graphene.Field(UserListResponseType)
    fetch_user = graphene.Field(UserResponseType, user_id=graphene.Int(required=True))

    @require_roles_with_response(UserListResponseType, ADMIN, CONTRIBUTOR, REVIEWER)
    async def resolve_fetch_users(self, info):
        pool = await get_db_pool()
        try:
            data = await service.get_users(pool)

            return UserListResponseType(
                status_code=200,
                status_message="Success",
                data=data
            )

        except Exception as e:
            return UserListResponseType(
                status_code=500,
                status_message=f"Failed: {str(e)}",
                data=[]
            )

    @require_roles_with_response(UserResponseType, ADMIN, CONTRIBUTOR, REVIEWER)
    async def resolve_fetch_user(self, info, user_id):
        pool = await get_db_pool()
        try:
            data = await service.get_user_by_id(pool, user_id)

            if not data:
                return UserResponseType(
                    status_code=404,
                    status_message="Failed",
                    data=None
                )

            return UserResponseType(
                status_code=200,
                status_message="Success",
                data=data
            )

        except Exception as e:
            return UserResponseType(
                status_code=500,
                status_message=f"Failed: {str(e)}",
                data=None
            )
