import graphene

from connector.database.postgresConnector import get_db_pool
import services.appConfigServicegraphql as service

from schemas.graphql.appConfigInputSchema import (
    AppConfigCreateInput,
    AppConfigUpdateInput,
)

from schemas.graphql.appConfigTypeSchema import (
    AppConfigMutationResponseType,
)

from services.auth.check_keycloakrole import check_roles_with_response
from services.auth.contibution_roles import ADMIN


class AddAppConfig(graphene.Mutation):
    class Arguments:
        input = AppConfigCreateInput(required=True)

    Output = AppConfigMutationResponseType

    @check_roles_with_response(AppConfigMutationResponseType, ADMIN)
    async def mutate(self, info, input):
        try:
            pool = await get_db_pool()
            config_id = await service.create_app_config(pool, dict(input))

            return AppConfigMutationResponseType(
                status_code=200,
                status_message="Success",
                data=f"Config created with ID {config_id}",
            )

        except ValueError as exc:
            return AppConfigMutationResponseType(
                status_code=400,
                status_message=str(exc),
                data=None,
            )

        except Exception as exc:
            return AppConfigMutationResponseType(
                status_code=500,
                status_message=str(exc),
                data=None,
            )


class UpdateAppConfig(graphene.Mutation):
    class Arguments:
        config_id = graphene.Int(required=True)
        input = AppConfigUpdateInput(required=True)

    Output = AppConfigMutationResponseType

    @check_roles_with_response(AppConfigMutationResponseType, ADMIN)
    async def mutate(self, info, config_id, input):
        try:
            pool = await get_db_pool()

            updated = await service.update_app_config(
                pool,
                config_id,
                dict(input),
            )

            if not updated:
                return AppConfigMutationResponseType(
                    status_code=404,
                    status_message="Config not found or no fields provided",
                    data=None,
                )

            return AppConfigMutationResponseType(
                status_code=200,
                status_message="Config updated successfully",
                data=f"Updated ID {updated}",
            )

        except ValueError as exc:
            return AppConfigMutationResponseType(
                status_code=400,
                status_message=str(exc),
                data=None,
            )

        except Exception as exc:
            return AppConfigMutationResponseType(
                status_code=500,
                status_message=str(exc),
                data=None,
            )


class DeleteAppConfig(graphene.Mutation):
    class Arguments:
        config_id = graphene.Int(required=True)

    Output = AppConfigMutationResponseType

    @check_roles_with_response(AppConfigMutationResponseType, ADMIN)
    async def mutate(self, info, config_id):
        try:
            pool = await get_db_pool()
            result = await service.delete_app_config(pool, config_id)

            if result == "DELETE 0":
                return AppConfigMutationResponseType(
                    status_code=404,
                    status_message="Config not found",
                    data=None,
                )

            return AppConfigMutationResponseType(
                status_code=200,
                status_message="Config deleted successfully",
                data=f"Deleted ID {config_id}",
            )

        except Exception as exc:
            return AppConfigMutationResponseType(
                status_code=500,
                status_message=str(exc),
                data=None,
            )


class AppConfigMutation(graphene.ObjectType):
    add_app_config = AddAppConfig.Field()
    update_app_config = UpdateAppConfig.Field()
    delete_app_config = DeleteAppConfig.Field()
