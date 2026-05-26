from services.validateA2AAgentService import validate_a2a_agent_service


class ValidateA2AAgentResponse:
    def __init__(self, status_code, status_message, data):
        self.statusCode = status_code
        self.statusMessage = status_message
        self.data = data


async def validate_a2a_agent(parent, info, input):
    try:
        a2a_config = input.get("a2aConfig")
        manifest_file = input.get("manifestFile")
        agent_name = input.get("agentName")

        if a2a_config is None:
            raise ValueError("a2aConfig is required")
        if manifest_file is None:
            raise ValueError("manifestFile is required")
        if not agent_name:
            raise ValueError("agentName is required")

        result = await validate_a2a_agent_service(a2a_config, agent_name, manifest_file)

        return ValidateA2AAgentResponse(
            status_code=result.get("status_code", 500),
            status_message=result.get("status_message", "Validation failed"),
            data=result.get("data"),
        )
    except Exception as exc:
        return ValidateA2AAgentResponse(
            status_code=500,
            status_message=f"Validation resolver error: {str(exc)}",
            data={"error": str(exc)},
        )