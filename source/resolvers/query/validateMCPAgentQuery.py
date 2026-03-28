from services.mcpValidatorService import validate_mcp_async


async def validate_mcp_agent(parent, info, input):

    try:
        manifest = input.get("manifest")

        if not manifest:
            raise Exception("manifest is required in input")

        print("\n========== GRAPHQL: VALIDATE MCP AGENT ==========\n")
        print(f"[DEBUG] Incoming manifest: {manifest}")

        result = await validate_mcp_async(manifest)  # ✅ FIX

        return {
            "data": {
                "validMcp": result.get("valid_mcp"),
                "errors": result.get("errors"),
                "warnings": result.get("warnings"),
                "mcpEndpoint": result.get("mcp_endpoint"),
                "toolCount": result.get("tool_count"),
                "tools": result.get("tools"),
                "analysis": result.get("analysis"),
                "recommendations": result.get("recommendations")
            },
            "statusCode": 200,
            "statusMessage": "MCP Agent validated successfully"
        }

    except Exception as e:

        print(f"[ERROR] MCP Validation failed: {str(e)}")

        return {
            "data": None,
            "statusCode": 500,
            "statusMessage": f"MCP Validation failed: {str(e)}"
        }
