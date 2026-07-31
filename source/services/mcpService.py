from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools
import json
from typing import Dict, Any, Optional

# Cache of MultiServerMCPClient instances keyed by the mcp_servers config so a
# single client is reused across function calls instead of creating a new one
# on every invocation.
_client_cache: Dict[str, MultiServerMCPClient] = {}


def _get_client(mcp_servers: Optional[Dict] = None) -> MultiServerMCPClient:
    """Return a shared MultiServerMCPClient for the given mcp_servers config."""
    servers = mcp_servers or {}
    cache_key = json.dumps(servers, sort_keys=True, default=str)
    client = _client_cache.get(cache_key)
    if client is None:
        client = MultiServerMCPClient(servers)
        _client_cache[cache_key] = client
    return client


async def _invoke_tool(
    tool_name: str,
    args: Dict[str, Any],
    mcp_servers: Optional[Dict] = None,
) -> Any:
    """
    Open a single MCP session, load its tools, invoke the requested tool and
    return the raw response. The session is deterministically closed when this
    coroutine returns.

    Using an explicit session (instead of MultiServerMCPClient.get_tools())
    ensures one session is opened and closed per operation rather than a new
    session being spawned for every tool discovery / invocation.
    """
    servers = mcp_servers or {}
    if not servers:
        raise RuntimeError("No MCP server configured")

    client = _get_client(servers)

    # Try each configured server and use the one that exposes the requested
    # tool. Tool discovery and invocation reuse the same single session so
    # only one session is opened/closed per operation.
    for server_name in servers:
        async with client.session(server_name) as session:
            tools_list = await load_mcp_tools(session)
            tools = {tool.name: tool for tool in tools_list}
            if tool_name in tools:
                return await tools[tool_name].ainvoke(args)

    raise RuntimeError(f"{tool_name} tool not found")


def _walk(obj: Any) -> Any:
    """Recursively walk an MCP response tree to find the payload dict."""
    # JSON string → parse
    if isinstance(obj, str):
        try:
            obj = json.loads(obj)
        except json.JSONDecodeError:
            return None

    # List → walk each item
    if isinstance(obj, list):
        for item in obj:
            result = _walk(item)
            if result:
                return result
        return None

    # MCP text wrapper
    if isinstance(obj, dict) and obj.get("type") == "text" and "text" in obj:
        return _walk(obj["text"])

    # Normal MCP payload
    if isinstance(obj, dict):
        return obj

    return None


async def create_repo( base_url: str, org_name: str, repo_name: str, admin_token: str, collaborator_username: str, description: str, visibility: str = "private", scm_type: str = "gitlab", mcp_servers: Optional[Dict] = None, ) -> Dict[str, Any]:
    try:
        safe_agent_name = repo_name.replace(" ", "")
        repo_name_to_create = f"{safe_agent_name}"

        # ---- MCP tool invocation (single session per operation) ----
        response = await _invoke_tool(
            "provision_repo_with_collaborator",
            {
                "scm_type": scm_type,
                "base_url": base_url,
                "org_name": org_name,
                "repo_name": repo_name_to_create,
                "admin_token": admin_token.strip(),
                "collaborator_username": collaborator_username,
                "visibility": visibility,
                "description": description
            },
            mcp_servers,
        )

        resp_dict = _walk(response)
        return resp_dict
    
    except Exception as e:
        print(str(e))
        return {
            "status": "error",
            "message": str(e),
            "data": None
        }
    
async def create_repo_pr( base_url: str, repo: str, token: str, branch: str, title: str, description: str, scm_type: str = "gitlab", mcp_servers: Optional[Dict] = None, ) -> Dict[str, Any]:
    """
    Download and extract a repository ZIP using MCP tools directly:
        - download_repo_zip
    """
    # ---- MCP tool invocation (single session per operation) ----
    response_pr = await _invoke_tool(
        "create_pull_request",
        {
            "scm_type": scm_type,
            "base_url": base_url,
            "repo": repo,
            "token": token,
            "source_branch": branch,
            "title": title,
            "description": description,
        },
        mcp_servers,
    )
    print("response_pr",response_pr)
    resp_dict_pr = _walk(response_pr)

    return resp_dict_pr

async def merge_repo_pr( base_url: str, repo: str, token: str, merge_ref: str, scm_type: str = "gitlab", mcp_servers: Optional[Dict] = None, ) -> Dict[str, Any]:
    """
    Download and extract a repository ZIP using MCP tools directly:
        - download_repo_zip
    """

    print("merge_ref", merge_ref, type(merge_ref))
    # ---- MCP tool invocation (single session per operation) ----
    response_merge = await _invoke_tool(
        "merge_pull_request",
        {
            "scm_type": scm_type,
            "base_url": base_url,
            "repo": repo,
            "token": token,
            "merge_request_iid": int(merge_ref)
        },
        mcp_servers,
    )
    print("response_pr",response_merge)
    resp_dict_merge = _walk(response_merge)

    return resp_dict_merge

async def reject_repo_pr(base_url: str, repo: str, token: str, merge_ref: str, scm_type: str = "gitlab", mcp_servers: Optional[Dict] = None) -> Dict[str, Any]:
    """
    Reject/close a pull request or merge request using MCP tools.
    """
    response_reject = await _invoke_tool(
        "reject_pull_request",
        {
            "scm_type": scm_type,
            "base_url": base_url,
            "repo": repo,
            "token": token,
            "merge_request_iid": int(merge_ref)
        },
        mcp_servers,
    )

    resp_dict_reject = _walk(response_reject)
    return resp_dict_reject