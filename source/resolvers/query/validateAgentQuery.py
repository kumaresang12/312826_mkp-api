from services.agentValidatorService import validate_agent_service
from services.auth.agent_contribution_authorization import check_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR


class ValidateAgentResponse:
    def __init__(self, status_code, status_message, data):
        self.data=data
        self.statusCode = status_code
        self.statusMessage = status_message

@check_roles_with_response(ValidateAgentResponse, ADMIN, CONTRIBUTOR,unauthorized_kwargs={"data": "User not authorized to perform the action"})
async def validate_agent(parent, info, input):

    try:
        manifest = input.get("manifest")
        mcp_config = input.get("mcpConfig")
        a2a_config = input.get("a2aConfig")

        if not manifest:
            raise Exception("manifest is required in input")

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
                "a2aDetails": result.get("a2a_details")
            }
        )

    except Exception as e:
        return ValidateAgentResponse(
            status_code=500,
            status_message=f"Validation failed: {str(e)}",
            data=None
        )
