import graphene
from connector.database.postgresConnector import get_db_pool
import services.appConfigServicegraphql as service
from schemas.graphql.appConfigInputSchema import (
    AppConfigCreateInput,
    AppConfigUpdateInput
)
from schemas.graphql.appConfigTypeSchema import (
    AppConfigMutationResponseType
)


class AddAppConfig(graphene.Mutation):
    class Arguments:
        input = AppConfigCreateInput(required=True)

    Output = AppConfigMutationResponseType

    async def mutate(self, info, input):
        pool = await get_db_pool()
        config_id = await service.create_app_config(pool, dict(input))

        return AppConfigMutationResponseType(
            status_code=200,
            status_message="Success",
            data=f"Config created with ID {config_id}"
        )


class UpdateAppConfig(graphene.Mutation):
    class Arguments:
        config_id = graphene.Int(required=True)
        input = AppConfigUpdateInput(required=True)

    Output = AppConfigMutationResponseType

    async def mutate(self, info, config_id, input):
        pool = await get_db_pool()

        updated = await service.update_app_config(
            pool,
            config_id,
            dict(input)
        )

        if not updated:
            return AppConfigMutationResponseType(
                status_code=404,
                status_message="Config not found or no fields provided",
                data=None
            )

        return AppConfigMutationResponseType(
            status_code=200,
            status_message="Config updated successfully",
            data=f"Updated ID {updated}"
        )


class DeleteAppConfig(graphene.Mutation):
    class Arguments:
        config_id = graphene.Int(required=True)

    Output = AppConfigMutationResponseType

    async def mutate(self, info, config_id):
        pool = await get_db_pool()
        result = await service.delete_app_config(pool, config_id)

        if result == "DELETE 0":
            return AppConfigMutationResponseType(
                status_code=404,
                status_message="Config not found",
                data=None
            )

        return AppConfigMutationResponseType(
            status_code=200,
            status_message="Config deleted successfully",
            data=f"Deleted ID {config_id}"
        )


class AppConfigMutation(graphene.ObjectType):
    add_app_config = AddAppConfig.Field()
    update_app_config = UpdateAppConfig.Field()
    delete_app_config = DeleteAppConfig.Field()
