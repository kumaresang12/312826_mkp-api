# agentValidatorService.py

import requests
from services.mcpValidatorService import validate_mcp_async
from connector.database.postgresConnector import get_db_pool

async def validate_agent_service(manifest, mcp_config=None):

    errors = []
    warnings = []

    contribution_type = manifest.get("contributionType")
    if contribution_type != "Deployed":
        raise Exception("Only Deployed agents are supported")

    agent_name = manifest.get("stepName")

    if not agent_name:
        raise Exception("stepName is required")

    deployment = manifest.get("deployment", {})

    base_url = deployment.get("service_endpoint", {}).get("base_url")

    if not base_url:
        raise Exception("deployment.service_endpoint.base_url is required")

    route = deployment.get("invocation_endpoint", {}).get("route")

    if route and not route.startswith("/"):
        route = "/" + route

    full_url = f"{base_url.rstrip('/')}{route}" if route else None

    has_ui_raw = deployment.get("hasUI", {}).get("enabled", False)
    has_ui_enabled = str(has_ui_raw).lower() == "true"
    
    if has_ui_enabled:
    
        if not full_url:
            raise Exception("invocation_endpoint.route is required when hasUI is true")

        try:
            response = requests.get(full_url, timeout=10)
            status = response.status_code

            if 200 <= status < 400:
                return {
                    "valid_manifest": True,
                    "errors": errors,
                    "warnings": warnings,
                    "agent_name": agent_name,
                    "agent_mode": "UI",
                    "health_status": None,
                    "chat_status": status,
                    "chat_response": "UI reachable",
                    "runtime_context": {
                        "base_url": base_url,
                        "route": route,
                        "full_url": full_url
                    }
                }

            else:
                raise Exception(f"UI returned non-success status: {status}")

        except requests.exceptions.RequestException as e:
            raise Exception(f"UI not reachable: {str(e)}") 

    else:

        if not mcp_config:
            raise Exception("mcp_config is required when hasUI is false")

        runtime_context = {
            "base_url": base_url,
            "route": route,
            "full_url": full_url
        }

        pool = await get_db_pool()
        mcp_result = await validate_mcp_async(mcp_config, runtime_context, pool)

        return {
            "valid_manifest": True,
            "errors": errors + mcp_result.get("errors", []),
            "warnings": warnings + mcp_result.get("warnings", []),
            "agent_name": agent_name,
            "agent_mode": "MCP",
            "health_status": None,
            "chat_status": None,
            "chat_response": None,
            "runtime_context": runtime_context,
            "mcp_details": {
                "endpoint": mcp_result.get("mcp_endpoint"),
                "tool_count": mcp_result.get("tool_count"),
                "tools": mcp_result.get("tools")
            }
        }
