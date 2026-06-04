import graphene
from connector.database.postgresConnector import get_db_pool
import services.appConfigSecretstoreServicegraphql as service

from schemas.graphql.appConfigSecretstoreInputSchema import (
    AppConfigSecretstoreCreateInput,
    AppConfigSecretstoreUpdateInput
)

from schemas.graphql.appConfigSecretstoreTypeSchema import (
    AppConfigSecretstoreMutationResponseType
)

from services.auth.check_keycloakrole import check_roles_with_response
from services.auth.contibution_roles import ADMIN


class AddAppConfigSecretstore(graphene.Mutation):
    class Arguments:
        input = AppConfigSecretstoreCreateInput(required=True)

    Output = AppConfigSecretstoreMutationResponseType

    @check_roles_with_response(AppConfigSecretstoreMutationResponseType, ADMIN)
    async def mutate(self, info, input):
        try:
            pool = await get_db_pool()
            config_id = await service.create_app_config_secretstore(pool, dict(input))

            return AppConfigSecretstoreMutationResponseType(
                status_code=200,
                status_message="Success",
                data=f"Config created with ID {config_id}"
            )

        except ValueError as e:
            return AppConfigSecretstoreMutationResponseType(
                status_code=500,
                status_message=str(e),
                data=None
            )


class UpdateAppConfigSecretstore(graphene.Mutation):
    class Arguments:
        config_id = graphene.Int(required=True)
        input = AppConfigSecretstoreUpdateInput(required=True)

    Output = AppConfigSecretstoreMutationResponseType

    @check_roles_with_response(AppConfigSecretstoreMutationResponseType, ADMIN)
    async def mutate(self, info, config_id, input):
        try:
            pool = await get_db_pool()

            updated = await service.update_app_config_secretstore(
                pool,
                config_id,
                dict(input)
            )

            if not updated:
                return AppConfigSecretstoreMutationResponseType(
                    status_code=404,
                    status_message="Config not found or no fields provided",
                    data=None
                )

            return AppConfigSecretstoreMutationResponseType(
                status_code=200,
                status_message="Config updated successfully",
                data=f"Updated ID {updated}"
            )

        except ValueError as e:
            return AppConfigSecretstoreMutationResponseType(
                status_code=500,
                status_message=str(e),
                data=None
            )


class DeleteAppConfigSecretstore(graphene.Mutation):
    class Arguments:
        config_id = graphene.Int(required=True)

    Output = AppConfigSecretstoreMutationResponseType

    @check_roles_with_response(AppConfigSecretstoreMutationResponseType, ADMIN)
    async def mutate(self, info, config_id):
        try:
            pool = await get_db_pool()
            result = await service.delete_app_config_secretstore(pool, config_id)

            if result == "DELETE 0":
                return AppConfigSecretstoreMutationResponseType(
                    status_code=404,
                    status_message="Config not found",
                    data=None
                )

            return AppConfigSecretstoreMutationResponseType(
                status_code=200,
                status_message="Config deleted successfully",
                data=f"Deleted ID {config_id}"
            )

        except Exception as e:
            return AppConfigSecretstoreMutationResponseType(
                status_code=500,
                status_message=str(e),
                data=None
            )


class AppConfigSecretstoreMutation(graphene.ObjectType):
    add_app_config_secretstore = AddAppConfigSecretstore.Field()
    update_app_config_secretstore = UpdateAppConfigSecretstore.Field()
    delete_app_config_secretstore = DeleteAppConfigSecretstore.Field()
