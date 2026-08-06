"""
Service layer for creating (provisioning) a repository in Azure DevOps
via the SCM MCP tool `provision_repo_with_collaborator`.

Contract (per ADO MCP migration doc):
  scm_type                : "ado"
  admin_token             : ADO PAT with project/repo admin rights
  namespace               : ADO organization
  workspace               : ADO project (case sensitive)
  repo_name               : new repository name
  collaborator_username   : user identity (UPN/email)
  service_account_username: ADO service account (NEW, required for ADO;
							grants PR contribute / policy-bypass perms)
  visibility              : "private" (default) | "public"
  description             : optional description
  base_url                : ADO base URL (default https://dev.azure.com)
"""
from typing import Any, Dict, Optional

from services.scmMcpCommon import (
	DEFAULT_ADO_BASE_URL,
	DEFAULT_SCM_TYPE,
	get_mcp_tools,
	parse_tool_response,
)


TOOL_NAME = "provision_repo_with_collaborator"


async def create_ado_repository(
	admin_token: str,
	namespace: str,
	workspace: str,
	repo_name: str,
	collaborator_username: str,
	service_account_username: Optional[str] = None,
	visibility: str = "private",
	description: str = "",
	base_url: str = DEFAULT_ADO_BASE_URL,
	scm_type: str = DEFAULT_SCM_TYPE,
) -> Dict[str, Any]:
	"""
	Invoke the SCM MCP `provision_repo_with_collaborator` tool for ADO.

	Returns a dict:
		{
			"tool_name": "provision_repo_with_collaborator",
			"status":    "success" | "error" | "failed",
			"message":   "<message from MCP>",
			"data":      { ...repo id / web url / clone url / etc... }
		}
	"""
	try:
		tools = await get_mcp_tools()

		if TOOL_NAME not in tools:
			raise RuntimeError(f"Tool '{TOOL_NAME}' not available on SCM MCP")

		safe_repo_name = (repo_name or "").replace(" ", "")

		payload = {
			"scm_type": scm_type or DEFAULT_SCM_TYPE,
			"admin_token": (admin_token or "").strip(),
			"namespace": namespace,
			"workspace": workspace,
			"repo_name": safe_repo_name,
			"collaborator_username": collaborator_username,
			"visibility": visibility or "private",
			"description": description or "",
			"base_url": base_url or DEFAULT_ADO_BASE_URL,
		}

		# service_account_username is ADO-only and used for PR/policy-bypass
		# permissions. Send it only if provided (otherwise MCP skips SA setup).
		if service_account_username:
			payload["service_account_username"] = service_account_username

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
