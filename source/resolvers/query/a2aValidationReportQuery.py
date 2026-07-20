import graphene

from services.getA2AValidationReportService import get_a2a_validation_report
from schemas.graphql.a2aValidationRunnerOutputSchema import AgentDetails
from schemas.graphql.a2aValidationReportInputSchema import ValidationReportInput


class A2AValidationReportQuery(graphene.ObjectType):

    get_a2a_validation_report = graphene.Field(
        AgentDetails,
        report=ValidationReportInput(required=True)
    )

    async def resolve_get_a2a_validation_report(
        self,
        info,
        report
    ):
        try:

            response = await get_a2a_validation_report(
                {
                    "contribution_id": report.contribution_id
                }
            )

            return AgentDetails(
                status=response["status"],
                status_message=response["status_message"],
                data=response["data"]
            )

        except Exception as e:

            return AgentDetails(
                status="FAILED",
                status_message=str(e),
                data={}
            )