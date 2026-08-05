"""
Shared helpers for talking to the SCM MCP server (Azure DevOps).
Reused by all ADO-related services (connection check, repo provisioning,
zip download, deprovisioning, etc.).
"""
import os
import json
from typing import Any, Dict

from langchain_mcp_adapters.client import MultiServerMCPClient


DEFAULT_ADO_BASE_URL = "https://dev.azure.com"
DEFAULT_SCM_TYPE = "ado"


def build_mcp_servers() -> Dict[str, Any]:
	"""Build MultiServerMCPClient config from SCM_MCP_URL env/configmap."""
	scm_mcp_url = os.getenv("SCM_MCP_URL")
	if not scm_mcp_url:
		raise ValueError("SCM_MCP_URL is not set in environment variables")

	return {
		"SCM_MCP": {
			"url": scm_mcp_url,
			"transport": "http",
		}
	}


def parse_tool_response(response: Any) -> Dict[str, Any]:
	"""
	Normalize an MCP tool response into a plain dict.

	Handles the common shapes:
	  - [{ 'type': 'text', 'text': '<json>' }, ...]
	  - '<json>' string
	  - dict payload
	"""
	try:
		if isinstance(response, list) and response:
			first = response[0]
			if isinstance(first, dict) and "text" in first:
				return json.loads(first["text"])
		if isinstance(response, str):
			return json.loads(response)
		if isinstance(response, dict):
			return response
	except (json.JSONDecodeError, KeyError, TypeError):
		pass
	return {"status": "error", "message": "Unrecognized MCP response shape"}


async def get_mcp_tools() -> Dict[str, Any]:
	"""Connect to the SCM MCP server and return a name->tool dict."""
	client = MultiServerMCPClient(build_mcp_servers())
	tools_list = await client.get_tools()
	return {tool.name: tool for tool in tools_list}
