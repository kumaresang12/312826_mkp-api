import graphene
from connector.database.postgresConnector import get_db_pool
import services.userService as service
from schemas.graphql.userInputSchema import UserCreateInput, UserUpdateInput
from schemas.graphql.userTypeSchema import UserMutationResponseType
from services.auth.check_keycloakrole import check_roles_with_response
from services.auth.contibution_roles import ADMIN


class CreateUsers(graphene.Mutation):
    class Arguments:
        input = UserCreateInput(required=True)

    Output = UserMutationResponseType

    @check_roles_with_response(UserMutationResponseType, ADMIN)
    async def mutate(self, info, input):
        pool = await get_db_pool()
        try:
            await service.create_user(pool, input)

        except Exception as e:
            return UserMutationResponseType(
                status_code=500,
                status_message="Failed",
                data=f"Error creating user: {str(e)}"
            )

        return UserMutationResponseType(
            status_code=200,
            status_message="Success",
            data="User created successfully"
        )


class UpdateUsers(graphene.Mutation):
    class Arguments:
        user_id = graphene.Int(required=True)
        input = UserUpdateInput(required=True)

    Output = UserMutationResponseType

    @check_roles_with_response(UserMutationResponseType, ADMIN)
    async def mutate(self, info, user_id, input):
        pool = await get_db_pool()
        try:
            result = await service.update_user(pool, user_id, input)

        except Exception as e:
            return UserMutationResponseType(
                status_code=500,
                status_message="Failed",
                data=f"Error updating user: {str(e)}"
            )

        if result == "UPDATE 0":
            return UserMutationResponseType(
                status_code=404,
                status_message="Failed",
                data=f"User with id {user_id} not found"
            )

        return UserMutationResponseType(
            status_code=200,
            status_message="Success",
            data=f"User with id {user_id} updated successfully"
        )


class DeleteUsers(graphene.Mutation):
    class Arguments:
        user_id = graphene.Int(required=True)

    Output = UserMutationResponseType

    @check_roles_with_response(UserMutationResponseType, ADMIN)
    async def mutate(self, info, user_id):
        pool = await get_db_pool()
        try:
            result = await service.delete_user(pool, user_id)

        except Exception as e:
            return UserMutationResponseType(
                status_code=500,
                status_message="Failed",
                data=f"Error deleting user: {str(e)}"
            )

        if result == "DELETE 0":
            return UserMutationResponseType(
                status_code=404,
                status_message="Failed",
                data=f"User with id {user_id} not found"
            )

        return UserMutationResponseType(
            status_code=200,
            status_message="Success",
            data=f"User with id {user_id} deleted successfully"
        )


class UserMutation(graphene.ObjectType):
    create_users = CreateUsers.Field()
    update_users = UpdateUsers.Field()
    delete_users = DeleteUsers.Field()
