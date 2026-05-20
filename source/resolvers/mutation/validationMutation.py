import graphene
from connector.database.postgresConnector import get_db_pool

import services.validationServicegraphql as service

from schemas.graphql.validationInputSchema import (
    ValidationCreateInput,
    ValidationUpdateInput,
    SaveValidationInput
)

from schemas.graphql.validationTypeSchema import (
    ValidationMutationResponseType
)

from services.auth.check_keycloakrole import check_roles_with_response
from services.auth.contibution_roles import ADMIN


class AddValidation(graphene.Mutation):

    class Arguments:
        input = ValidationCreateInput(required=True)

    Output = ValidationMutationResponseType

    @check_roles_with_response(ValidationMutationResponseType, ADMIN)
    async def mutate(self, info, input):

        pool = await get_db_pool()

        validation_id = await service.create_validation(pool, dict(input))

        return ValidationMutationResponseType(
            status_code=200,
            status_message="Success",
            data=f"Validation created with ID {validation_id}"
        )


class UpdateValidation(graphene.Mutation):

    class Arguments:
        validation_id = graphene.Int(required=True)
        input = ValidationUpdateInput(required=True)

    Output = ValidationMutationResponseType

    @check_roles_with_response(ValidationMutationResponseType, ADMIN)
    async def mutate(self, info, validation_id, input):

        pool = await get_db_pool()

        updated = await service.update_validation(
            pool,
            validation_id,
            dict(input)
        )

        if not updated:
            return ValidationMutationResponseType(
                status_code=404,
                status_message="Validation not found",
                data=None
            )

        return ValidationMutationResponseType(
            status_code=200,
            status_message="Success",
            data="Validation updated successfully"
        )


class DeleteValidation(graphene.Mutation):

    class Arguments:
        validation_id = graphene.Int(required=True)

    Output = ValidationMutationResponseType
    
    @check_roles_with_response(ValidationMutationResponseType, ADMIN)
    async def mutate(self, info, validation_id):

        pool = await get_db_pool()

        await service.delete_validation(pool, validation_id)

        return ValidationMutationResponseType(
            status_code=200,
            status_message="Success",
            data="Validation deleted successfully"
        )


class SaveValidation(graphene.Mutation):

    class Arguments:
        input = SaveValidationInput(required=True)

    Output = ValidationMutationResponseType
    
    @check_roles_with_response(ValidationMutationResponseType, ADMIN)
    async def mutate(self, info, input):

        pool = await get_db_pool()

        checks_data = [dict(check) for check in input.checks]

        updated_count = await service.save_validation_config(
            pool,
            input.department_id,
            checks_data
        )

        return ValidationMutationResponseType(
            status_code=200,
            status_message="Validation configuration updated",
            data=f"{updated_count} records updated"
        )


class ValidationMutation(graphene.ObjectType):

    add_validation = AddValidation.Field()
    update_validation = UpdateValidation.Field()
    delete_validation = DeleteValidation.Field()
    save_validation = SaveValidation.Field()
