from services.reportGenerationService import generate_a2a_report_from_manifest_and_contribution


class ReportGenerationResponse:
    def __init__(self, status_code, status_message, validation_response, report, report_name=None):
        self.statusCode = status_code
        self.statusMessage = status_message
        self.validationResponse = validation_response
        self.report = report
        self.reportName = report_name


async def generate_a2a_report(parent, info, contribution_id, agent_name=None):
    try:
        if not contribution_id or not str(contribution_id).strip():
            raise ValueError("contribution_id is required")

        result = await generate_a2a_report_from_manifest_and_contribution(
            contribution_id=str(contribution_id),
        )

        return ReportGenerationResponse(
            status_code=result.get("status_code", 500),
            status_message=result.get("status_message", "Report generation failed"),
            validation_response=result.get("validation_response"),
            report=result.get("report"),
            report_name=result.get("report_name"),
        )

    except Exception as exc:
        return ReportGenerationResponse(
            status_code=400,
            status_message="A2A report generation failed",
            validation_response={"error": str(exc)},
            report=None,
            report_name=None,
        )
