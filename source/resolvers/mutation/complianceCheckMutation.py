import graphene
from connector.database.postgresConnector import get_db_pool
import services.complianceCheckServicegraphql as service
from schemas.graphql.complianceCheckInputSchema import (
    ComplianceCheckCreateInput,
    ComplianceCheckUpdateInput,
    SaveComplianceCheckInput
)
from schemas.graphql.complianceCheckTypeSchema import (
    ComplianceCheckMutationResponseType
)


class AddCustomComplianceCheck(graphene.Mutation):
    class Arguments:
        input = ComplianceCheckCreateInput(required=True)

    Output = ComplianceCheckMutationResponseType

    async def mutate(self, info, input):
        pool = await get_db_pool()
        check_id = await service.create_compliance_check(pool, dict(input))

        return ComplianceCheckMutationResponseType(
            status_code=200,
            status_message="Success",
            data=f"Compliance check created with ID {check_id}"
        )


class UpdateComplianceCheck(graphene.Mutation):
    class Arguments:
        compliance_check_id = graphene.Int(required=True)
        input = ComplianceCheckUpdateInput(required=True)

    Output = ComplianceCheckMutationResponseType

    async def mutate(self, info, compliance_check_id, input):
        pool = await get_db_pool()
        update_data = dict(input)

        updated = await service.update_compliance_check(
            pool,
            compliance_check_id,
            update_data
        )

        if not updated:
            return ComplianceCheckMutationResponseType(
                status_code=404,
                status_message="Compliance check not found or no fields provided",
                data=None
            )

        return ComplianceCheckMutationResponseType(
            status_code=200,
            status_message="Success",
            data="Compliance check updated successfully"
        )


class DeleteComplianceCheck(graphene.Mutation):
    class Arguments:
        compliance_check_id = graphene.Int(required=True)

    Output = ComplianceCheckMutationResponseType

    async def mutate(self, info, compliance_check_id):
        pool = await get_db_pool()
        result = await service.delete_compliance_check(pool, compliance_check_id)

        if result == "DELETE 0":
            return ComplianceCheckMutationResponseType(
                status_code=404,
                status_message="Compliance check not found",
                data=None
            )

        return ComplianceCheckMutationResponseType(
            status_code=200,
            status_message="Success",
            data="Compliance check deleted successfully"
        )


class SaveComplianceCheck(graphene.Mutation):
    class Arguments:
        input = SaveComplianceCheckInput(required=True)

    Output = ComplianceCheckMutationResponseType

    async def mutate(self, info, input):
        pool = await get_db_pool()

        checks_data = [dict(check) for check in input.checks]

        updated_count = await service.save_compliance_check_config(
            pool,
            checks_data
        )

        if updated_count == 0:
            return ComplianceCheckMutationResponseType(
                status_code=404,
                status_message="No compliance checks were updated",
                data=None
            )

        return ComplianceCheckMutationResponseType(
            status_code=200,
            status_message="Compliance checks updated successfully",
            data=f"{updated_count} records updated"
        )

class ComplianceCheckMutation(graphene.ObjectType):
    add_custom_compliance_check = AddCustomComplianceCheck.Field()
    update_compliance_check = UpdateComplianceCheck.Field()
    delete_compliance_check = DeleteComplianceCheck.Field()
    save_compliance_check = SaveComplianceCheck.Field()
