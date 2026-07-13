import json
from services.agentValidatorService import validate_agent_service
from services.auth.agent_contribution_authorization import check_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR


class ValidateAgentResponse:
    def __init__(self, status_code, status_message, data):
        self.data=data
        self.statusCode = status_code
        self.statusMessage = status_message

async def load_json_file(uploaded_file):

    if not uploaded_file:
        return None

    try:
        content = await uploaded_file.read()
        text = content.decode("utf-8")
        return json.loads(text)

    except json.JSONDecodeError:
        raise Exception(
            f"Invalid JSON in file: {uploaded_file.filename}"
        )

    except UnicodeDecodeError:
        raise Exception(
            f"Unable to decode file: {uploaded_file.filename}"
        )

def derive_validate_agent_status(result):
    if result.get("agent_mode") != "UI":
        return 200, "Validated successfully"

    ui_validation = result.get("ui_validation") or {}

    endpoint_ok = (
        ui_validation
        .get("endpoint_accessibility", {})
        .get("success") is True
    )

    response_time_ok = (
        ui_validation
        .get("response_time", {})
        .get("success") is True
    )

    valid_manifest = result.get("valid_manifest") is True

    if valid_manifest and endpoint_ok and response_time_ok:
        return 200, "UI validation completed successfully"

    return 400, "UI validation completed with issues"


@check_roles_with_response(ValidateAgentResponse, ADMIN, CONTRIBUTOR,unauthorized_kwargs={"data": "User not authorized to perform the action"})
async def validate_agent(parent, info, manifestFile, mcpManifestFile=None, a2aManifestFile=None):

    try:
        manifest = await load_json_file(manifestFile)
        if not manifest:
            raise Exception("manifest is required")

        mcp_config = await load_json_file(mcpManifestFile)
        a2a_config = await load_json_file(a2aManifestFile)

        result = await validate_agent_service(manifest, mcp_config, a2a_config)
        status_code, status_message = derive_validate_agent_status(result)

        return ValidateAgentResponse(
            status_code=status_code,
            status_message=status_message,
            data={
                "validManifest": result.get("valid_manifest"),
                "errors": result.get("errors"),
                "warnings": result.get("warnings"),
                "suggestions": result.get("suggestions"),
                "agentName": result.get("agent_name"),
                "agentMode": result.get("agent_mode"),
                "healthStatus": result.get("health_status"),
                "chatStatus": result.get("chat_status"),
                "chatResponse": result.get("chat_response"),
                "mcpDetails": result.get("mcp_details"),
                "a2aDetails": result.get("a2a_details"),
                "llmAnalysis": result.get("llmAnalysis"),
                "uiValidation": result.get("ui_validation")
            }
        )

    except Exception as e:
        return ValidateAgentResponse(
            status_code=500,
            status_message=f"Validation failed: {str(e)}",
            data=None
        )
