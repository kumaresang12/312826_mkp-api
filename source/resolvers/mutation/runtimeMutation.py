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

        pool = await get_db_pool()

        runtime_id = await service.create_runtime(pool, dict(input))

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

        updated = await service.update_runtime(
            pool,
            runtime_id,
            dict(input)
        )

        if not updated:
            return RuntimeMutationResponseType(
                status_code=404,
                status_message="Failed",
                data="Runtime not find unable to update the runtime"
            )

        return RuntimeMutationResponseType(
            status_code=200,
            status_message="Success",
            data="Runtime updated successfully"
        )


class RuntimeMutation(graphene.ObjectType):

    add_runtime = AddRuntime.Field()
    update_runtime = UpdateRuntime.Field()
