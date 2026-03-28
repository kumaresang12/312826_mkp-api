from services.agentValidatorService import validate_agent_service


def validate_agent(parent, info, input):

    try:
        manifest = input.get("manifest")
        if not manifest:
            raise Exception("manifest is required in input")

        result = validate_agent_service(manifest)

        return {
            "data": {
                "validManifest": result.get("valid_manifest"),
                "errors": result.get("errors"),
                "warnings": result.get("warnings"),
                "agentName": result.get("agent_name"),
                "agentMode": result.get("agent_mode"),
                "healthStatus": result.get("health_status"),
                "chatStatus": result.get("chat_status"),
                "chatResponse": result.get("chat_response")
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
