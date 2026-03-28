from services.agentValidatorService import validate_agent_service


def validate_agent(parent, info, input):

    try:
        manifest = input.get("manifest")
        mcp_config = input.get("mcpConfig")

        if not manifest:
            raise Exception("manifest is required in input")

        result = await validate_agent_service(manifest, mcp_config)

        return {
            "data": {
                "validManifest": result.get("validManifest"),
                "errors": result.get("errors"),
                "warnings": result.get("warnings"),
                "agentName": result.get("agentName"),
                "agentMode": result.get("agentMode"),
                "healthStatus": result.get("healthStatus"),
                "chatStatus": result.get("chatStatus"),
                "chatResponse": result.get("chatResponse"),
                "runtimeContext": result.get("runtimeContext")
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
