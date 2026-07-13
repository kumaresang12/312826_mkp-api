import graphene
from connector.database.postgresConnector import get_db_pool
import services.llmconfigService as service
from schemas.graphql.llmconfigInputSchema import LlmConfigCreateInput
from schemas.graphql.llmconfigTypeSchema import LlmConfigMutationResponseType
from schemas.llmconfig import LlmconfigCreate
from services.auth.check_keycloakrole import check_roles_with_response
from services.auth.contibution_roles import ADMIN


class CreateLlmConfig(graphene.Mutation):
    class Arguments:
        input = LlmConfigCreateInput(required=True)

    Output = LlmConfigMutationResponseType
    
    @check_roles_with_response(LlmConfigMutationResponseType, ADMIN)
    async def mutate(self, info, input):
        pool = await get_db_pool()
        try:
            model_obj = LlmconfigCreate(**input)
            await service.create_llm_config(pool, model_obj)
        except Exception as e:
            return LlmConfigMutationResponseType(
                status_code=500,
                status_message="Failed",
                data=f"Error creating LLM config: {str(e)}"
            )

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
    @check_roles_with_response(LlmConfigMutationResponseType, ADMIN)
    async def mutate(self, info, llm_id, input):
        pool = await get_db_pool()
        try:
            model_obj = LlmconfigCreate(**input)
            result = await service.update_llm_config(pool, llm_id, model_obj)
        except Exception as e:
            return LlmConfigMutationResponseType(
                status_code=500,
                status_message="Failed",
                data=f"Error updating LLM config: {str(e)}"
            )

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
    
    @check_roles_with_response(LlmConfigMutationResponseType, ADMIN)
    async def mutate(self, info, llm_id):
        pool = await get_db_pool()
        try:
            result = await service.delete_llm_config(pool, llm_id)
        except Exception as e:
            return LlmConfigMutationResponseType(
                status_code=500,
                status_message="Failed",
                data=f"Error deleting LLM config: {str(e)}"
            )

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
