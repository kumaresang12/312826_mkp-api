from langchain_mcp_adapters.client import MultiServerMCPClient
import json
from typing import Dict, Any, Optional

async def create_repo( base_url: str, org_name: str, repo_name: str, admin_token: str, collaborator_username: str, description: str, visibility: str = "private", scm_type: str = "gitlab", mcp_servers: Optional[Dict] = None, ) -> Dict[str, Any]:
    try:
        safe_agent_name = repo_name.replace(" ", "")
        repo_name_to_create = f"{safe_agent_name}"

        # ---- MCP client & tools ----
        client = MultiServerMCPClient(mcp_servers or {})
        tools_list = await client.get_tools()
        tools = {tool.name: tool for tool in tools_list}

        if "provision_repo_with_collaborator" not in tools:
            raise RuntimeError("provision_repo_with_collaborator tool not found")

        create_repo_and_add_user_tool = tools["provision_repo_with_collaborator"]
        response = await create_repo_and_add_user_tool.ainvoke(
            {
                "scm_type": scm_type,
                "base_url": base_url,
                "org_name": org_name,
                "repo_name": repo_name_to_create,
                "admin_token": admin_token.strip(),
                "collaborator_username": collaborator_username,
                "visibility": visibility,
                "description": description
            }
        )

        def _walk(obj: Any) -> str | None:
            """Recursively walk response tree to find zip_base64"""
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
    # ---- MCP client & tools ----
    client = MultiServerMCPClient(mcp_servers or {})
    tools_list = await client.get_tools()
    tools = {tool.name: tool for tool in tools_list}
    if "create_pull_request" not in tools:
        raise RuntimeError("create_pull_request tool not found")
    create_pull_request_tool = tools["create_pull_request"]
    response_pr = await create_pull_request_tool.ainvoke(
        {
            "scm_type": scm_type,
            "base_url": base_url,
            "repo": repo,
            "token": token,
            "source_branch": branch,
            "title": title,
            "description": description,
        }
    )
    print("response_pr",response_pr)
    def _walk(obj: Any) -> str | None:
        """Recursively walk response tree to find zip_base64"""
        # 1️⃣ JSON string → parse
        if isinstance(obj, str):
            try:
                obj = json.loads(obj)
            except json.JSONDecodeError:
                return None
        # 2️⃣ List → walk each item
        if isinstance(obj, list):
            for item in obj:
                result = _walk(item)
                if result:
                    return result
            return None
        # 3️⃣ MCP text wrapper
        if isinstance(obj, dict) and obj.get("type") == "text" and "text" in obj:
            return _walk(obj["text"])
        # 4️⃣ Normal MCP payload
        if isinstance(obj, dict):
            return obj
        return None
    resp_dict_pr = _walk(response_pr)
   
    return resp_dict_pr

async def merge_repo_pr( base_url: str, repo: str, token: str, merge_ref: str, scm_type: str = "gitlab", mcp_servers: Optional[Dict] = None, ) -> Dict[str, Any]:
    """
    Download and extract a repository ZIP using MCP tools directly:
        - download_repo_zip
    """

    print("merge_ref", merge_ref, type(merge_ref))
    # ---- MCP client & tools ----
    client = MultiServerMCPClient(mcp_servers or {})
    tools_list = await client.get_tools()
    tools = {tool.name: tool for tool in tools_list}
    if "merge_pull_request" not in tools:
        raise RuntimeError("merge_pull_request tool not found")
    merge_pull_request_tool = tools["merge_pull_request"]
    response_merge = await merge_pull_request_tool.ainvoke(
        {
            "scm_type": scm_type,
            "base_url": base_url,
            "repo": repo,
            "token": token,
            "merge_request_iid": int(merge_ref)
        }
    )
    print("response_pr",response_merge)
    def _walk(obj: Any) -> str | None:
        """Recursively walk response tree to find zip_base64"""
        # 1️⃣ JSON string → parse
        if isinstance(obj, str):
            try:
                obj = json.loads(obj)
            except json.JSONDecodeError:
                return None
        # 2️⃣ List → walk each item
        if isinstance(obj, list):
            for item in obj:
                result = _walk(item)
                if result:
                    return result
            return None
        # 3️⃣ MCP text wrapper
        if isinstance(obj, dict) and obj.get("type") == "text" and "text" in obj:
            return _walk(obj["text"])
        # 4️⃣ Normal MCP payload
        if isinstance(obj, dict):
            return obj
        return None
    resp_dict_merge = _walk(response_merge)
   
    return resp_dict_merge

async def reject_repo_pr(base_url: str, repo: str, token: str, merge_ref: str, scm_type: str = "gitlab", mcp_servers: Optional[Dict] = None) -> Dict[str, Any]:
    """
    Reject/close a pull request or merge request using MCP tools.
    """
    client = MultiServerMCPClient(mcp_servers or {})
    tools_list = await client.get_tools()
    tools = {tool.name: tool for tool in tools_list}

    if "reject_pull_request" not in tools:
        raise RuntimeError("reject_pull_request tool not found")

    reject_pull_request_tool = tools["reject_pull_request"]
    response_reject = await reject_pull_request_tool.ainvoke(
        {
            "scm_type": scm_type,
            "base_url": base_url,
            "repo": repo,
            "token": token,
            "merge_request_iid": int(merge_ref)
        }
    )

    def _walk(obj: Any) -> str | None:
        if isinstance(obj, str):
            try:
                obj = json.loads(obj)
            except json.JSONDecodeError:
                return None
        if isinstance(obj, list):
            for item in obj:
                result = _walk(item)
                if result:
                    return result
            return None
        if isinstance(obj, dict) and obj.get("type") == "text" and "text" in obj:
            return _walk(obj["text"])
        if isinstance(obj, dict):
            return obj
        return None

    resp_dict_reject = _walk(response_reject)
    return resp_dict_reject