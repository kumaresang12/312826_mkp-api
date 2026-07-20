import json

from services.reportGenerationService import generate_a2a_report_from_manifest_and_contribution


class ReportGenerationResponse:
    def __init__(self, status_code, status_message, validation_response, report, report_name=None):
        self.statusCode = status_code
        self.statusMessage = status_message
        self.validationResponse = validation_response
        self.report = report
        self.reportName = report_name


async def load_json_file(uploaded_file):
    if not uploaded_file:
        return None

    try:
        content = await uploaded_file.read()
        text = content.decode("utf-8")
        return json.loads(text)

    except json.JSONDecodeError:
        raise Exception(f"Invalid JSON in file: {uploaded_file.filename}")

    except UnicodeDecodeError:
        raise Exception(f"Unable to decode file: {uploaded_file.filename}")


async def generate_a2a_report(parent, info, manifestFile, contribution_id):
    try:
        manifest = await load_json_file(manifestFile)
        if manifest is None:
            raise ValueError("manifestFile is required")

        if not contribution_id or not str(contribution_id).strip():
            raise ValueError("contribution_id is required")

        result = await generate_a2a_report_from_manifest_and_contribution(
            manifest=manifest,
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
