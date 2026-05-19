import graphene
from schemas.graphql.validateVectorConfigSchema import (
    OperationResult,
    ValidationData,
    ValidationResponse
)
from services.validateVectorDbConfig import validate_milvus
from services.auth.check_kcrole_settings import check_roles_data_none
from services.auth.contibution_roles import ADMIN


class ValidateMilvus(graphene.Mutation):
    """
    Runs a quick validation against Milvus using the provided credentials.
    It checks connection and performs a few basic operations to ensure everything works.
    """

    class Arguments:
        host = graphene.String(required=True)
        port = graphene.Int(required=True)
        username = graphene.String(required=True)
        password = graphene.String(required=True)

    Output = ValidationResponse

    @check_roles_data_none(ValidationResponse, ADMIN)
    async def mutate(self, info, host, port, username, password):
        try:
            # Call the service layer to perform all validation steps
            operations = await validate_milvus(
                host=host,
                port=port,
                username=username,
                password=password,
            )

            total_ops = len(operations)
            success_ops = sum(1 for op in operations if op["success"])

            # If every step passed, everything is good
            if success_ops == total_ops:
                status_code = 200
                status_message = "Validation successful"
                validation_successful = True

            # If nothing worked (most likely connection or credentials issue)
            elif success_ops == 0:
                status_code = 400
                status_message = "Validation failed"
                validation_successful = False

            # If some steps passed but others failed
            else:
                status_code = 207
                status_message = "Validation partially successful"
                validation_successful = False

            return ValidationResponse(
                status_code=status_code,
                status_message=status_message,
                data=ValidationData(
                    validation_successful=validation_successful,
                    operations=[OperationResult(**op) for op in operations],
                ),
            )

        except Exception as exc:
            # This block handles unexpected errors (not validation failures)
            # For example: service crash, timeout, or coding issue
            return ValidationResponse(
                status_code=500,
                status_message="Internal validation error",
                data=ValidationData(
                    validation_successful=False,
                    operations=[
                        OperationResult(
                            name="system_error",
                            success=False,
                            message=str(exc),
                        )
                    ],
                ),
            )

