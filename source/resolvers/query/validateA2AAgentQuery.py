import json
from services.validateA2AAgentService import validate_a2a_agent_service
from services.logging.validatorLogger import validator_logger


class ValidateA2AAgentResponse:
    def __init__(self, status_code, status_message, data):
        self.statusCode = status_code
        self.statusMessage = status_message
        self.data = data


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


async def validate_a2a_agent(parent, info, manifestFile, a2aConfig):
    try:
        validator_logger.info("A2A validation request received")

        manifest = await load_json_file(manifestFile)
        if manifest is None:
            raise ValueError("manifestFile is required")
        validator_logger.info("manifestFile parsed as valid JSON")

        a2a_config = await load_json_file(a2aConfig)
        if a2a_config is None:
            raise ValueError("a2aConfig is required")
        validator_logger.info("a2aConfig parsed as valid JSON")

        agent_name = manifest.get("stepName") or manifest.get("step_name")
        if not agent_name:
            raise ValueError("stepName is required in manifest to derive agentName")
        validator_logger.info(f"Derived agent_name={agent_name} from manifest")

        validator_logger.info(f"Invoking validate_a2a_agent_service, agent_name={agent_name}")
        result = await validate_a2a_agent_service(a2a_config, agent_name, manifest)

        status_code = result.get("status_code", 500)
        if status_code == 200:
            validator_logger.info(f"A2A validation completed: status_code={status_code}")
        else:
            validator_logger.warning(f"A2A validation completed: status_code={status_code}")

        return ValidateA2AAgentResponse(
            status_code=status_code,
            status_message=result.get("status_message", "Validation failed"),
            data=result.get("data"),
        )
    except Exception as exc:
        validator_logger.error(f"A2A validation exception: {str(exc)}")
        return ValidateA2AAgentResponse(
            status_code=400,
            status_message="A2A validation failed",
            data={
                "validManifest": False,
                "validA2Aagent": False,
                "errors": [str(exc)],
                "warnings": [],
                "suggestions": [
                    "Ensure manifestFile and a2aConfig are valid JSON files.",
                    "Ensure the manifest includes stepName or step_name to derive agentName.",
                ],
                "agentName": None,
                "agentMode": "A2A",
                "streaming": None,
                "inputMode": None,
                "responseKind": None,
                "taskState": None,
                "agentResponseSummary": None,
                "rawAgentResponse": None,
                "manifestHealthResult": None,
            },
        )
