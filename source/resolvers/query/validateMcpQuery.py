import json
from services.mcpAgentValidatorService import validate_mcp_agent_service
from services.logging.validatorLogger import validator_logger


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
            raise Exception(f"{field_name} must contain a JSON object")

        return parsed_json

    except json.JSONDecodeError as e:
        raise Exception(
            f"Invalid JSON in {field_name}. "
            f"Line {e.lineno}, Column {e.colno}: {e.msg}"
        )

    except UnicodeDecodeError:
        raise Exception(f"Unable to decode {field_name}. File must be UTF-8 JSON")


async def validate_mcp(parent, info, manifestFile, mcpManifestFile):
    try:
        validator_logger.info("MCP validation request received")

        manifest = await load_json_file(manifestFile, "manifestFile")
        agent_name = manifest.get("stepName", "unknown")
        validator_logger.info(f"manifestFile parsed as valid JSON, agent_name={agent_name}")

        mcp_config = await load_json_file(mcpManifestFile, "mcpManifestFile")
        validator_logger.info("mcpManifestFile parsed as valid JSON")

        validator_logger.info(f"Invoking validate_mcp_agent_service, agent_name={agent_name}")
        result = await validate_mcp_agent_service(
            manifest=manifest,
            mcp_config=mcp_config
        )

        status_code = 200 if not result.get("errors") else 400
        error_count = len(result.get("errors") or [])
        warning_count = len(result.get("warnings") or [])

        if status_code == 200:
            validator_logger.info(
                f"MCP validation completed: status_code={status_code}, errors={error_count}, warnings={warning_count}"
            )
        else:
            validator_logger.warning(
                f"MCP validation completed: status_code={status_code}, errors={error_count}, warnings={warning_count}"
            )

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
                "errors": result.get("errors"),
                "warnings": result.get("warnings"),
                "suggestions": result.get("suggestions"),
                "agentName": result.get("agent_name"),
                "agentMode": result.get("agent_mode"),
                "chatStatus": result.get("chat_status"),
                "chatResponse": result.get("chat_response"),
                "runtimeContext": result.get("runtime_context"),
                "mcpDetails": result.get("mcp_details"),
            }
        )

    except Exception as e:
        validator_logger.error(f"MCP validation exception: {str(e)}")
        return ValidateMcpResponse(
            status_code=400,
            status_message="MCP validation failed",
            data={
                "validManifest": False,
                "validMcp": False,
                "errors": [str(e)],
                "warnings": [],
                "suggestions": [
                    "Upload valid JSON files for both manifestFile and mcpManifestFile.",
                    "Ensure the main manifest has deployment.service_endpoint.base_url and deployment.invocation_endpoint.route.",
                    "Ensure the MCP manifest has deployment.agentAsMCP.enabled set to true."
                ],
                "agentName": None,
                "agentMode": "MCP",
                "chatStatus": None,
                "chatResponse": None,
                "runtimeContext": None,
                "mcpDetails": None,
            }
        )
