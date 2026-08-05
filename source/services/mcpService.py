from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools
import base64
import io
import json
import logging
import zipfile
from pathlib import Path
from urllib.parse import urlparse
from typing import Dict, Any, Optional

# Quiet the noisy streamable-HTTP transport logger. It emits an INFO line for
# every "Received session ID" and GET-stream reconnect, which floods the pod
# logs and makes it look like sessions are leaking. Raising it to WARNING keeps
# only real problems while our own [MCP] open/close markers remain visible.
logging.getLogger("mcp.client.streamable_http").setLevel(logging.WARNING)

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
        print(f"[MCP] Opening session for server '{server_name}' (tool='{tool_name}')")
        async with client.session(server_name) as session:
            print(f"[MCP] Session OPENED for server '{server_name}'")
            try:
                tools_list = await load_mcp_tools(session)
                tools = {tool.name: tool for tool in tools_list}
                if tool_name in tools:
                    result = await tools[tool_name].ainvoke(args)
                    print(f"[MCP] Tool '{tool_name}' invoked on server '{server_name}'")
                    return result
            finally:
                print(f"[MCP] Closing session for server '{server_name}' (tool='{tool_name}')")
        print(f"[MCP] Session CLOSED for server '{server_name}'")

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


def _build_ado_repo_url(base_url: str, namespace: str, workspace: str, repo_name: str) -> str:
    """
    Build the full Azure DevOps git repository URL.

    ADO PR tools (create/merge/reject_pull_request) do not accept namespace/workspace;
    the adapter derives organization/project by parsing the repository URL. So we pass
    the full URL: https://dev.azure.com/{organization}/{project}/_git/{repo}
      - namespace = ADO organization
      - workspace = ADO project
    If repo_name already looks like a full URL, it is returned unchanged.
    """
    if repo_name and "://" in repo_name:
        return repo_name

    host = (base_url or "https://dev.azure.com").rstrip("/")
    return f"{host}/{namespace}/{workspace}/_git/{repo_name}"


async def create_repo( base_url: str, org_name: str, repo_name: str, admin_token: str, collaborator_username: str, description: str, visibility: str = "private", scm_type: str = "gitlab", mcp_servers: Optional[Dict] = None, workspace: Optional[str] = None, service_account_username: Optional[str] = None, ) -> Dict[str, Any]:
    try:
        safe_agent_name = repo_name.replace(" ", "")
        repo_name_to_create = f"{safe_agent_name}"

        if (scm_type or "").lower() == "ado":
            tool_args = {
                "scm_type": scm_type,
                "base_url": base_url,
                "namespace": org_name,
                "workspace": workspace,
                "repo_name": repo_name_to_create,
                "admin_token": admin_token.strip(),
                "collaborator_username": collaborator_username,
                "service_account_username": service_account_username,
                "visibility": visibility,
                "description": description,
            }
        else:
            tool_args = {
                "scm_type": scm_type,
                "base_url": base_url,
                "org_name": org_name,
                "repo_name": repo_name_to_create,
                "admin_token": admin_token.strip(),
                "collaborator_username": collaborator_username,
                "visibility": visibility,
                "description": description,
            }

        # ---- MCP tool invocation (single session per operation) ----
        response = await _invoke_tool(
            "provision_repo_with_collaborator",
            tool_args,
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

async def create_repo_pr( base_url: str, repo: str, token: str, branch: str, title: str, description: str, scm_type: str = "gitlab", mcp_servers: Optional[Dict] = None, repository: Optional[str] = None, namespace: Optional[str] = None, workspace: Optional[str] = None, ) -> Dict[str, Any]:
    """
    Download and extract a repository ZIP using MCP tools directly:
        - download_repo_zip
    """
    if (scm_type or "").lower() == "ado":
        # ADO PR tools resolve org/project by parsing the repository URL,
        # so pass the full ADO git URL as `repository`.
        ado_repo = _build_ado_repo_url(base_url, namespace, workspace, repository or repo)
        tool_args = {
            "scm_type": scm_type,
            "base_url": base_url,
            "repository": ado_repo,
            "token": token,
            "source_branch": branch,
            "title": title,
            "description": description,
        }
    else:
        tool_args = {
            "scm_type": scm_type,
            "base_url": base_url,
            "repo": repo,
            "token": token,
            "source_branch": branch,
            "title": title,
            "description": description,
        }

    # ---- MCP tool invocation (single session per operation) ----
    response_pr = await _invoke_tool(
        "create_pull_request",
        tool_args,
        mcp_servers,
    )
    print("response_pr",response_pr)
    resp_dict_pr = _walk(response_pr)

    return resp_dict_pr

async def merge_repo_pr( base_url: str, repo: str, token: str, merge_ref: str, scm_type: str = "gitlab", mcp_servers: Optional[Dict] = None, repository: Optional[str] = None, namespace: Optional[str] = None, workspace: Optional[str] = None, ) -> Dict[str, Any]:
    """
    Download and extract a repository ZIP using MCP tools directly:
        - download_repo_zip
    """

    print("merge_ref", merge_ref, type(merge_ref))
    if (scm_type or "").lower() == "ado":
        ado_repo = _build_ado_repo_url(base_url, namespace, workspace, repository or repo)
        tool_args = {
            "scm_type": scm_type,
            "base_url": base_url,
            "repository": ado_repo,
            "token": token,
            "pull_request_id": int(merge_ref),
        }
    else:
        tool_args = {
            "scm_type": scm_type,
            "base_url": base_url,
            "repo": repo,
            "token": token,
            "merge_request_iid": int(merge_ref),
        }

    # ---- MCP tool invocation (single session per operation) ----
    response_merge = await _invoke_tool(
        "merge_pull_request",
        tool_args,
        mcp_servers,
    )
    print("response_pr",response_merge)
    resp_dict_merge = _walk(response_merge)

    return resp_dict_merge

async def reject_repo_pr(base_url: str, repo: str, token: str, merge_ref: str, scm_type: str = "gitlab", mcp_servers: Optional[Dict] = None, repository: Optional[str] = None, namespace: Optional[str] = None, workspace: Optional[str] = None) -> Dict[str, Any]:
    """
    Reject/close a pull request or merge request using MCP tools.
    """
    if (scm_type or "").lower() == "ado":
        ado_repo = _build_ado_repo_url(base_url, namespace, workspace, repository or repo)
        tool_args = {
            "scm_type": scm_type,
            "base_url": base_url,
            "repository": ado_repo,
            "token": token,
            "pull_request_id": int(merge_ref),
        }
    else:
        tool_args = {
            "scm_type": scm_type,
            "base_url": base_url,
            "repo": repo,
            "token": token,
            "merge_request_iid": int(merge_ref),
        }

    response_reject = await _invoke_tool(
        "reject_pull_request",
        tool_args,
        mcp_servers,
    )

    resp_dict_reject = _walk(response_reject)
    return resp_dict_reject


def _parse_github_repo_url(repo_url: str) -> tuple[str, str]:
    parsed = urlparse(repo_url)

    if not parsed.scheme or not parsed.netloc:
        raise ValueError("Invalid GitHub repo URL")

    path = parsed.path.strip("/")

    if path.count("/") != 1:
        raise ValueError("Invalid GitHub repo URL format (expected owner/repo)")

    base_url = f"{parsed.scheme}://{parsed.netloc}"
    repo = path

    return base_url, repo


def _parse_gitlab_repo_url(repo_url: str) -> tuple[str, str]:
    parsed = urlparse(repo_url)

    if not parsed.scheme or not parsed.netloc:
        raise ValueError("Invalid GitLab repo URL")

    path_parts = [p for p in parsed.path.split("/") if p]

    if len(path_parts) < 2:
        raise ValueError("Invalid GitLab repo URL format")

    if path_parts[0].lower() == "gitlab":
        base_url = f"{parsed.scheme}://{parsed.netloc}/gitlab"
        repo = "/".join(path_parts[1:])
    else:
        base_url = f"{parsed.scheme}://{parsed.netloc}"
        repo = "/".join(path_parts)

    return base_url, repo


def _parse_ado_repo_url(repo_url: str) -> tuple[str, str]:
    """
    Parse an Azure DevOps repository URL of the form
    https://dev.azure.com/{organization}/{project}/_git/{repo}

    Returns (base_url, repo) where:
      - base_url = scheme://host (e.g. https://dev.azure.com)
      - repo     = the full repository URL (the ADO adapter parses
                   organization/project/repo from it)
    """
    parsed = urlparse(repo_url)

    if not parsed.scheme or not parsed.netloc:
        raise ValueError("Invalid Azure DevOps repo URL")

    base_url = f"{parsed.scheme}://{parsed.netloc}"
    repo = repo_url

    return base_url, repo


def extract_zip_base64(response: Any) -> str:
    def _walk_zip(obj: Any) -> str | None:
        if isinstance(obj, str):
            try:
                obj = json.loads(obj)
            except json.JSONDecodeError:
                return None

        if isinstance(obj, list):
            for item in obj:
                result = _walk_zip(item)
                if result:
                    return result
            return None

        if isinstance(obj, dict) and obj.get("type") == "text" and "text" in obj:
            return _walk_zip(obj["text"])

        if isinstance(obj, dict):
            # New SCM MCP shape: {"status": "...", "data": {"zip_base64": "..."}}
            data = obj.get("data")
            if isinstance(data, dict):
                zip_base64 = data.get("zip_base64")
                if zip_base64:
                    return zip_base64

            # Direct shape: {"zip_base64": "..."}
            direct = obj.get("zip_base64")
            if isinstance(direct, str) and direct:
                return direct

            # Legacy nested shape: {"zip_base64": {"data": {"zip_base64": "..."}}}
            if isinstance(direct, dict):
                nested = direct.get("data")
                if isinstance(nested, dict):
                    zip_base64 = nested.get("zip_base64")
                    if zip_base64:
                        return zip_base64

        return None

    zip_base64 = _walk_zip(response)

    if not zip_base64:
        raise RuntimeError("ZIP base64 data not found in MCP response")

    return zip_base64


async def clone_repo( repo_url: str, token: str, name: str, base_dir: Path, contribution_id: str, branch: str = "master", scm_type: str = "gitlab", mcp_servers: Optional[Dict] = None, ) -> Path:
    base_url, repo = None, None
    if scm_type == "ado":
        base_url, repo = _parse_ado_repo_url(repo_url)
    elif scm_type == "gitlab":
        base_url, repo = _parse_gitlab_repo_url(repo_url)
    elif scm_type == "github":
        base_url, repo = _parse_github_repo_url(repo_url)

    safe_name = name.replace(" ", "")
    workspace = base_dir / f"{contribution_id}_{safe_name}"
    workspace.mkdir(parents=True, exist_ok=True)

    response = await _invoke_tool(
        "download_repo_zip",
        {
            "scm_type": scm_type,
            "base_url": base_url,
            "repo": repo,
            "branch": branch,
            "token": token,
        },
        mcp_servers,
    )

    zip_base64 = extract_zip_base64(response)

    if not zip_base64:
        raise RuntimeError("ZIP base64 data not returned by download_repo_zip")

    try:
        zip_bytes = base64.b64decode(zip_base64)
    except Exception as e:
        raise RuntimeError("Failed to decode base64 ZIP") from e

    try:
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
            z.extractall(workspace)
    except zipfile.BadZipFile:
        raise RuntimeError("Decoded content is not a valid ZIP archive")

    return workspace