"""
Service layer for pushing (committing) code files into an existing
Azure DevOps repository via the SCM MCP tool `commit_code`.

MCP tool signature (per scmmcp/main.py):
  commit_code(scm_type, token, branch, commit_message, files,
			  base_url=None, repository="")

`files` is a list of dicts. Typical shape supported by the ADO adapter:
	[
	  { "path": "src/app.py", "content": "<utf-8 text>",           "action": "create" },
	  { "path": "README.md",  "content": "<utf-8 text>",           "action": "update" },
	  { "path": "old.py",     "action": "delete" }
	]

Note: For ADO repositories the `repository` value is the ADO repo name.
Org (`namespace`) / project (`workspace`) context is resolved by the
MCP server-side ADO adapter — the tool itself does NOT accept those
kwargs, so we must not send them.
"""
from typing import Any, Dict, List, Optional

from services.scmMcpCommon import (
	DEFAULT_ADO_BASE_URL,
	DEFAULT_SCM_TYPE,
	get_mcp_tools,
	parse_tool_response,
)


TOOL_NAME = "commit_code"


async def push_code_to_ado_repository(
	token: str,
	repository: str,
	branch: str,
	commit_message: str,
	files: List[Dict[str, Any]],
	base_url: str = DEFAULT_ADO_BASE_URL,
	scm_type: str = DEFAULT_SCM_TYPE,
) -> Dict[str, Any]:
	"""
	Invoke the SCM MCP `commit_code` tool.

	Returns:
		{
			"tool_name": "commit_code",
			"status":    "success" | "error" | "failed",
			"message":   "<message from MCP>",
			"data":      { ...commit sha / ref / etc... }
		}
	"""
	try:
		if not files:
			raise ValueError("`files` must be a non-empty list of file entries")

		tools = await get_mcp_tools()

		if TOOL_NAME not in tools:
			raise RuntimeError(f"Tool '{TOOL_NAME}' not available on SCM MCP")

		payload = {
			"scm_type": scm_type or DEFAULT_SCM_TYPE,
			"token": (token or "").strip(),
			"branch": branch,
			"commit_message": commit_message,
			"files": files,
			"base_url": base_url or DEFAULT_ADO_BASE_URL,
			"repository": repository,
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
