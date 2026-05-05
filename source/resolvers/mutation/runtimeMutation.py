import graphene
from connector.database.postgresConnector import get_db_pool
import services.runtimeServicegraphql as service

from schemas.graphql.runtimeInputSchema import (
    RuntimeCreateInput,
    RuntimeUpdateInput
)

from schemas.graphql.runtimeTypeSchema import (
    RuntimeMutationResponseType
)
from services.auth.check_kcrole_settings import check_roles_data_string
from services.auth.contibution_roles import ADMIN

class AddRuntime(graphene.Mutation):

    class Arguments:
        input = RuntimeCreateInput(required=True)

    Output = RuntimeMutationResponseType

    @check_roles_data_string(RuntimeMutationResponseType, ADMIN)
    async def mutate(self, info, input):

        pool = await get_db_pool()

        try:
            runtime_id = await service.create_runtime(pool, dict(input))
        except Exception as e:
            return RuntimeMutationResponseType(
                status_code=400,
                status_message="Failed",
                data=str(e)
            )

        return RuntimeMutationResponseType(
            status_code=200,
            status_message="Success",
            data=f"Runtime created with ID {runtime_id}"
        )


class UpdateRuntime(graphene.Mutation):

    class Arguments:
        runtime_id = graphene.Int(required=True)
        input = RuntimeUpdateInput(required=True)

    Output = RuntimeMutationResponseType

    @check_roles_data_string(RuntimeMutationResponseType, ADMIN)
    async def mutate(self, info, runtime_id, input):

        pool = await get_db_pool()

        try:
            updated = await service.update_runtime(
                pool,
                runtime_id,
                dict(input)
            )
        except Exception as e:
            return RuntimeMutationResponseType(
                status_code=400,
                status_message="Failed",
                data=str(e)
            )

        if not updated:
            return RuntimeMutationResponseType(
                status_code=404,
                status_message="Failed",
                data="Runtime not found or nothing to update"
            )

        return RuntimeMutationResponseType(
            status_code=200,
            status_message="Success",
            data="Runtime updated successfully"
        )


class DeleteRuntime(graphene.Mutation):

    class Arguments:
        runtime_id = graphene.Int(required=True)

    Output = RuntimeMutationResponseType

    @check_roles_data_string(RuntimeMutationResponseType, ADMIN)
    async def mutate(self, info, runtime_id):

        pool = await get_db_pool()

        deleted = await service.delete_runtime(pool, runtime_id)

        if not deleted:
            return RuntimeMutationResponseType(
                status_code=404,
                status_message="Failed",
                data="Runtime not found"
            )

        return RuntimeMutationResponseType(
            status_code=200,
            status_message="Success",
            data="Runtime deleted successfully"
        )


class RuntimeMutation(graphene.ObjectType):

    add_runtime = AddRuntime.Field()
    update_runtime = UpdateRuntime.Field()
    delete_runtime = DeleteRuntime.Field()
