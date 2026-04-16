from services.agentValidatorService import validate_agent_service


async def validate_agent(parent, info, input):

    try:
        manifest = input.get("manifest")
        mcp_config = input.get("mcpConfig")
        a2a_config = input.get("a2aConfig")

        if not manifest:
            raise Exception("manifest is required in input")

        result = await validate_agent_service(manifest, mcp_config, a2a_config)

        return {
            "data": {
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
            },
            "statusCode": 200,
            "statusMessage": "Validated successfully"
        }

    except Exception as e:

        return {
            "data": None,
            "statusCode": 500,
            "statusMessage": f"Validation failed: {str(e)}"
        }
