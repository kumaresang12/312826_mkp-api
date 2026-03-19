import graphene
from connector.database.postgresConnector import get_db_pool
import services.llmconfigServicegraphql as service
from schemas.graphql.llmconfigInputSchema import LlmConfigCreateInput
from schemas.graphql.llmconfigTypeSchema import LlmConfigMutationResponseType


class CreateLlmConfig(graphene.Mutation):
    class Arguments:
        input = LlmConfigCreateInput(required=True)

    Output = LlmConfigMutationResponseType

    async def mutate(self, info, input):
        pool = await get_db_pool()
        await service.create_llm_config(pool, dict(input))

        return LlmConfigMutationResponseType(
            status_code=200,
            status_message="Success",
            data="LLM config created successfully"
        )


class UpdateLlmConfig(graphene.Mutation):
    class Arguments:
        llm_id = graphene.Int(required=True)
        input = LlmConfigCreateInput(required=True)

    Output = LlmConfigMutationResponseType

    async def mutate(self, info, llm_id, input):
        pool = await get_db_pool()
        result = await service.update_llm_config(pool, llm_id, dict(input))

        if result == "UPDATE 0":
            return LlmConfigMutationResponseType(
                status_code=404,
                status_message="Failed",
                data=f"LLM config with id {llm_id} not found"
            )

        return LlmConfigMutationResponseType(
            status_code=200,
            status_message="Success",
            data=f"LLM config with id {llm_id} updated successfully"
        )


class DeleteLlmConfig(graphene.Mutation):
    class Arguments:
        llm_id = graphene.Int(required=True)

    Output = LlmConfigMutationResponseType

    async def mutate(self, info, llm_id):
        pool = await get_db_pool()
        result = await service.delete_llm_config(pool, llm_id)

        if result == "DELETE 0":
            return LlmConfigMutationResponseType(
                status_code=404,
                status_message="Failed",
                data=f"LLM config with id {llm_id} not found"
            )

        return LlmConfigMutationResponseType(
            status_code=200,
            status_message="Success",
            data=f"LLM config with id {llm_id} deleted successfully"
        )


class LlmConfigMutation(graphene.ObjectType):
    create_llm_config = CreateLlmConfig.Field()
    update_llm_config = UpdateLlmConfig.Field()
    delete_llm_config = DeleteLlmConfig.Field()
