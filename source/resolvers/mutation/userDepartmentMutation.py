import graphene
from connector.database.postgresConnector import get_db_pool
import services.userDepartmentService as service
from schemas.graphql.userDepartmentInputSchema import (
    AddDepartmentsToUserInput,
    RemoveDepartmentsFromUserInput
)
from schemas.graphql.userDepartmentTypeSchema import UserDepartmentMutationResponseType
from services.auth.check_keycloakrole import check_roles_with_response
from services.auth.contibution_roles import ADMIN


class AddDepartmentsToUser(graphene.Mutation):
    class Arguments:
        input = AddDepartmentsToUserInput(required=True)

    Output = UserDepartmentMutationResponseType

    @check_roles_with_response(UserDepartmentMutationResponseType, ADMIN)
    async def mutate(self, info, input):
        pool = await get_db_pool()
        try:
            result = await service.add_departments_to_user(
                pool,
                input.user_id,
                input.department_ids
            )

            return UserDepartmentMutationResponseType(
                status_code=200,
                status_message="Success",
                data=result["message"]
            )

        except Exception as e:
            return UserDepartmentMutationResponseType(
                status_code=500,
                status_message="Failed",
                data=f"Error adding departments to user: {str(e)}"
            )


class RemoveDepartmentsFromUser(graphene.Mutation):
    class Arguments:
        input = RemoveDepartmentsFromUserInput(required=True)

    Output = UserDepartmentMutationResponseType

    @check_roles_with_response(UserDepartmentMutationResponseType, ADMIN)
    async def mutate(self, info, input):
        pool = await get_db_pool()
        try:
            result = await service.remove_departments_from_user(
                pool,
                input.user_id,
                input.department_ids
            )

            return UserDepartmentMutationResponseType(
                status_code=200,
                status_message="Success",
                data=result["message"]
            )

        except Exception as e:
            return UserDepartmentMutationResponseType(
                status_code=500,
                status_message="Failed",
                data=f"Error removing departments from user: {str(e)}"
            )


class UserDepartmentMutation(graphene.ObjectType):
    add_departments_to_user = AddDepartmentsToUser.Field()
    remove_departments_from_user = RemoveDepartmentsFromUser.Field()
