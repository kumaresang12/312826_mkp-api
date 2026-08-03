import json

from services.mcpAgentValidatorService import validate_mcp_agent_service


class ValidateMcpResponse:
    def __init__(self, status_code, status_message, data):
        self.data = data
        self.statusCode = status_code
        self.statusMessage = status_message


async def load_json_file(uploaded_file, field_name):
    if not uploaded_file:
        raise Exception(f"{field_name} is required")

    try:
        content = await uploaded_file.read()

        if not content:
            raise Exception(f"{field_name} is empty")

        text = content.decode("utf-8")
        parsed_json = json.loads(text)

        if not isinstance(parsed_json, dict):
            raise Exception(
                f"{field_name} must contain a JSON object"
            )

        return parsed_json

    except json.JSONDecodeError as e:
        raise Exception(
            f"Invalid JSON in {field_name}. "
            f"Line {e.lineno}, Column {e.colno}: {e.msg}"
        )

    except UnicodeDecodeError:
        raise Exception(
            f"Unable to decode {field_name}. "
            f"File must be UTF-8 JSON"
        )


async def load_optional_json_file(uploaded_file, field_name):
    """
    Load an optional JSON upload.

    Returns None when the file is not supplied.
    If the file is supplied, it must contain a valid JSON object.
    """
    if not uploaded_file:
        return None

    return await load_json_file(
        uploaded_file=uploaded_file,
        field_name=field_name
    )


async def validate_mcp(
    parent,
    info,
    manifestFile,
    mcpManifestFile=None
):
    try:
        manifest = await load_json_file(
            uploaded_file=manifestFile,
            field_name="manifestFile"
        )

        mcp_config = await load_optional_json_file(
            uploaded_file=mcpManifestFile,
            field_name="mcpManifestFile"
        )

        result = await validate_mcp_agent_service(
            manifest=manifest,
            mcp_config=mcp_config
        )

        errors = result.get("errors") or []
        status_code = 200 if not errors else 400

        return ValidateMcpResponse(
            status_code=status_code,
            status_message=(
                "MCP validation completed successfully"
                if status_code == 200
                else "MCP validation completed with issues"
            ),
            data={
                "validManifest": result.get("valid_manifest"),
                "validMcp": result.get("valid_mcp"),
                "errors": errors,
                "warnings": result.get("warnings") or [],
                "suggestions": result.get("suggestions") or [],
                "agentName": result.get("agent_name"),
                "agentMode": result.get("agent_mode"),
                "chatStatus": result.get("chat_status"),
                "chatResponse": result.get("chat_response"),
                "runtimeContext": result.get("runtime_context"),
                "mcpDetails": result.get("mcp_details"),
            }
        )

    except Exception as e:
        return ValidateMcpResponse(
            status_code=400,
            status_message="MCP validation failed",
            data={
                "validManifest": False,
                "validMcp": False,
                "errors": [str(e)],
                "warnings": [],
                "suggestions": [
                    "Upload a valid JSON object in manifestFile.",
                    (
                        "Ensure the main manifest contains "
                        "deployment.service_endpoint.base_url."
                    ),
                    (
                        "Ensure the main manifest contains "
                        "deployment.invocation_endpoint.route."
                    ),
                    (
                        "Ensure deployment.hasUI.config.authentication.type "
                        "contains the MCP endpoint authentication type when "
                        "authentication is required."
                    ),
                    (
                        "The optional mcpManifestFile must contain valid JSON "
                        "when it is supplied."
                    ),
                ],
                "agentName": None,
                "agentMode": "MCP",
                "chatStatus": None,
                "chatResponse": None,
                "runtimeContext": None,
                "mcpDetails": None,
            }
        )
