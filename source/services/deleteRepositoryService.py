"""
Service layer for deleting (deprovisioning) an Azure DevOps repository
and revoking collaborator access via the SCM MCP tool
`deprovision_repo_and_revoke_access`.

Contract (per ADO MCP migration doc):
  scm_type              : "ado"
  admin_token           : ADO PAT with delete permissions
  namespace             : ADO organization
  workspace             : ADO project (case sensitive)
  repo_name             : repository name to delete
  collaborator_username : user identity (UPN/email) whose access is revoked
  base_url              : ADO base URL (default https://dev.azure.com)

Note: service_account_username is NOT accepted by this tool.
"""
from typing import Any, Dict

from services.scmMcpCommon import (
	DEFAULT_ADO_BASE_URL,
	DEFAULT_SCM_TYPE,
	get_mcp_tools,
	parse_tool_response,
)


TOOL_NAME = "deprovision_repo_and_revoke_access"


async def delete_ado_repository(
	admin_token: str,
	namespace: str,
	workspace: str,
	repo_name: str,
	collaborator_username: str,
	base_url: str = DEFAULT_ADO_BASE_URL,
	scm_type: str = DEFAULT_SCM_TYPE,
) -> Dict[str, Any]:
	"""
	Invoke the SCM MCP `deprovision_repo_and_revoke_access` tool for ADO.

	Returns:
		{
			"tool_name": "deprovision_repo_and_revoke_access",
			"status":    "success" | "error" | "failed",
			"message":   "<message from MCP>",
			"data":      { ...any extra payload fields... }
		}
	"""
	try:
		tools = await get_mcp_tools()

		if TOOL_NAME not in tools:
			raise RuntimeError(f"Tool '{TOOL_NAME}' not available on SCM MCP")

		payload = {
			"scm_type": scm_type or DEFAULT_SCM_TYPE,
			"admin_token": (admin_token or "").strip(),
			"namespace": namespace,
			"workspace": workspace,
			"repo_name": (repo_name or "").replace(" ", ""),
			"collaborator_username": collaborator_username,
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
