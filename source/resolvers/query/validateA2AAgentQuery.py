import json
from services.validateA2AAgentService import validate_a2a_agent_service
from services.auth.agent_contribution_authorization import check_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR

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

@check_roles_with_response(ValidateA2AAgentResponse, ADMIN, CONTRIBUTOR,unauthorized_kwargs={"data": "User not authorized to perform the action"})
async def validate_a2a_agent(parent, info, manifestFile, a2aConfig):
    try:
        manifest = await load_json_file(manifestFile)
        if manifest is None:
            raise ValueError("manifestFile is required")

        a2a_config = await load_json_file(a2aConfig)
        if a2a_config is None:
            raise ValueError("a2aConfig is required")

        agent_name = manifest.get("stepName") or manifest.get("step_name")
        if not agent_name:
            raise ValueError("stepName is required in manifest to derive agentName")

        result = await validate_a2a_agent_service(a2a_config, agent_name, manifest)

        return ValidateA2AAgentResponse(
            status_code=result.get("status_code", 500),
            status_message=result.get("status_message", "Validation failed"),
            data=result.get("data"),
        )
    except Exception as exc:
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
