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


class AddRuntime(graphene.Mutation):

    class Arguments:
        input = RuntimeCreateInput(required=True)

    Output = RuntimeMutationResponseType

    async def mutate(self, info, input):

        data = dict(input)
        runtime_type = data.get("runtime_type")

        if runtime_type == "managed":
            if not data.get("cloud_provider") or not data.get("runtime_service"):
                return RuntimeMutationResponseType(
                    status_code=400,
                    status_message="Failed",
                    data="cloud_provider and runtime_service are required for managed runtime"
                )

        elif runtime_type == "common":
            if not data.get("namespace") or not data.get("common_runtime_type"):
                return RuntimeMutationResponseType(
                    status_code=400,
                    status_message="Failed",
                    data="namespace and common_runtime_type are required for common runtime"
                )

        else:
            return RuntimeMutationResponseType(
                status_code=400,
                status_message="Failed",
                data="Invalid runtime_type"
            )

        pool = await get_db_pool()

        try:
            runtime_id = await service.create_runtime(pool, data)
        except Exception as e:
            return RuntimeMutationResponseType(
                status_code=500,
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
                status_code=500,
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
