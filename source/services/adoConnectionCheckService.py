"""
Service layer for verifying connectivity to an Azure DevOps
organization/project via the SCM MCP tool `test_scm_org_connection`.
"""
from typing import Any, Dict

from services.scmMcpCommon import (
    DEFAULT_ADO_BASE_URL,
    DEFAULT_SCM_TYPE,
    get_mcp_tools,
    parse_tool_response,
)


TOOL_NAME = "test_scm_org_connection"


async def check_ado_org_connection(
    token: str,
    namespace: str,
    workspace: str,
    base_url: str = DEFAULT_ADO_BASE_URL,
    scm_type: str = DEFAULT_SCM_TYPE,
) -> Dict[str, Any]:
    """
    Invoke the SCM MCP `test_scm_org_connection` tool for Azure DevOps.
    """
    try:
        tools = await get_mcp_tools()

        if TOOL_NAME not in tools:
            raise RuntimeError(f"Tool '{TOOL_NAME}' not available on SCM MCP")

        payload = {
            "scm_type": scm_type or DEFAULT_SCM_TYPE,
            "token": token,
            "namespace": namespace,
            "workspace": workspace,
            "base_url": base_url or DEFAULT_ADO_BASE_URL,
        }

        response = await tools[TOOL_NAME].ainvoke(payload)
        parsed = parse_tool_response(response)

        return {
            "tool_name": TOOL_NAME,
            "status": parsed.get("status"),
            "message": parsed.get("message"),
            "data": {k: v for k, v in parsed.items() if k not in ("status", "message")},
        }

    except Exception as e:
        return {
            "tool_name": TOOL_NAME,
            "status": "failed",
            "message": str(e),
            "data": {},
        }