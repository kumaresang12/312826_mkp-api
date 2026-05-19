import json
from services.agentValidatorService import validate_agent_service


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

async def validate_agent(parent, info, manifestFile, mcpManifestFile=None, a2aManifestFile=None):

    try:
        manifest = await load_json_file(manifestFile)
        if not manifest:
            raise Exception("manifest is required")

        mcp_config = await load_json_file(mcpManifestFile)
        a2a_config = await load_json_file(a2aManifestFile)

        result = await validate_agent_service(manifest, mcp_config, a2a_config)

        return ValidateAgentResponse(
            status_code=200,
            status_message="Validated successfully",
            data={
                "validManifest": result.get("valid_manifest"),
                "errors": result.get("errors"),
                "warnings": result.get("warnings"),
                "agentName": result.get("agent_name"),
                "agentMode": result.get("agent_mode"),
                "healthStatus": result.get("health_status"),
                "chatStatus": result.get("chat_status"),
                "chatResponse": result.get("chat_response"),
                "runtimeContext": result.get("runtime_context"),
                "mcpDetails": result.get("mcp_details"),
                "a2aDetails": result.get("a2a_details"),
                "llmAnalysis": result.get("llmAnalysis")
            }
        )

    except Exception as e:
        return ValidateAgentResponse(
            status_code=500,
            status_message=f"Validation failed: {str(e)}",
            data=None
        )
