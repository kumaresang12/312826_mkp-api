# agentValidatorService.py

import requests
from services.mcpValidatorService import validate_mcp_async
from services.a2aValidatorService import validate_a2a_async
from connector.database.postgresConnector import get_db_pool

async def validate_agent_service(manifest, mcp_config=None, a2a_config=None):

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

    has_ui_raw = deployment.get("hasUI", {}).get("enabled", False)
    has_ui_enabled = str(has_ui_raw).lower() == "true"
   
    has_mcp = mcp_config is not None
    has_a2a = a2a_config is not None

    if not has_ui_enabled:
        if has_mcp and has_a2a:
            raise Exception("Only one of mcpConfig or a2aConfig must be provided")

        if not has_mcp and not has_a2a:
            raise Exception("Either mcpConfig or a2aConfig must be provided")

    full_url = None
    if not has_a2a and route:
        full_url = f"{base_url.rstrip('/')}{route}"
    elif has_a2a and route:
        warnings.append("invocation_endpoint.route is ignored for A2A agents")


    if has_ui_enabled and (has_mcp or has_a2a):
        raise Exception("UI agents cannot have mcpConfig or a2aConfig")
    
    if has_ui_enabled:
    
        if not route:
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
                        "full_url": full_url,
                    }
                }

            else:
                raise Exception(f"UI returned non-success status: {status}")

        except requests.exceptions.RequestException as e:
            raise Exception(f"UI not reachable: {str(e)}") 

    runtime_context = {
        "base_url": base_url,
        "route": route,
        "full_url": full_url,
        "agent_name": agent_name
    }

    pool = await get_db_pool()

    if has_mcp:

        if not full_url:
            raise Exception("invocation_endpoint.route is required for MCP agents")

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

    if has_a2a:

        a2a_result = await validate_a2a_async(
            a2a_config,
            runtime_context,
            pool
        )

        # Build a2a_details based on whether it's a gateway or single agent
        a2a_details = {
            "valid_a2a": a2a_result.get("valid_a2a"),
            "rpc_endpoint": a2a_result.get("rpc_endpoint"),
            "is_gateway": a2a_result.get("is_gateway", False)
        }

        # Add gateway-specific fields
        if a2a_result.get("is_gateway"):
            a2a_details["gateway_info"] = a2a_result.get("gateway_info")
            a2a_details["agent_validations"] = a2a_result.get("agent_validations")
        else:
            # Add single-agent fields
            a2a_details["agent_card"] = a2a_result.get("agent_card")
            a2a_details["capabilities"] = a2a_result.get("capabilities")

        return {
            "valid_manifest": True,
            "errors": errors + a2a_result.get("errors", []),
            "warnings": warnings + a2a_result.get("warnings", []),
            "agent_name": agent_name,
            "agent_mode": "A2A",
            "health_status": None,
            "chat_status": a2a_result.get("chat_status"),
            "chat_response": a2a_result.get("chat_response"),
            "runtime_context": runtime_context,
            "a2a_details": a2a_details
        }

    raise Exception("Invalid configuration")
