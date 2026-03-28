# agentValidatorService.py

import requests
from services.mcpValidatorService import validate_mcp_service


def validate_agent_service(manifest, mcp_config=None):

    errors = []
    warnings = []

    # -----------------------------------
    # Basic Validations
    # -----------------------------------
    contribution_type = manifest.get("contributionType")

    if contribution_type != "Deployed":
        raise Exception("Only Deployed agents are supported")

    agent_name = manifest.get("stepName")

    if not agent_name:
        raise Exception("stepName is required")

    deployment = manifest.get("deployment", {})

    # -----------------------------------
    # Build Base URL
    # -----------------------------------
    base_url = deployment.get("service_endpoint", {}).get("base_url")

    if not base_url:
        raise Exception("deployment.service_endpoint.base_url is required")

    route = deployment.get("invocation_endpoint", {}).get("route")

    if route and not route.startswith("/"):
        route = "/" + route

    full_url = f"{base_url.rstrip('/')}{route}" if route else None

    # -----------------------------------
    # hasUI Check
    # -----------------------------------
    has_ui_raw = deployment.get("hasUI", {}).get("enabled", False)
    has_ui_enabled = str(has_ui_raw).lower() == "true"

    # -----------------------------------
    # CASE 1: UI Agent
    # -----------------------------------
    if has_ui_enabled:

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
                warnings.append(f"UI returned non-success status: {status}")

        except Exception as e:
            raise Exception(f"UI not reachable: {str(e)}")

    # -----------------------------------
    # CASE 2: MCP Agent (NO UI)
    # -----------------------------------
    else:

        if not mcp_config:
            raise Exception("mcp_config is required when hasUI is false")

        print("\n[INFO] hasUI is false → Using MCP validation\n")

        runtime_context = {
            "base_url": base_url,
            "route": route,
            "full_url": full_url
        }

        mcp_result = validate_mcp_service(mcp_config, runtime_context)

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

            # Optional but VERY useful for debugging/UI
            "mcp_details": {
                "endpoint": mcp_result.get("mcp_endpoint"),
                "tool_count": mcp_result.get("tool_count"),
                "tools": mcp_result.get("tools"),
                "analysis": mcp_result.get("analysis"),
                "recommendations": mcp_result.get("recommendations")
            }
        }
