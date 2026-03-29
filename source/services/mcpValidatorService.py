import asyncio
from typing import Dict, Any, List
import httpx
import traceback

from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport

from services.agentAuthenticationServicegraphql import get_agent_authentication_by_id


async def check_endpoint_accessibility(
    url: str,
    headers: Dict[str, str],
    timeout: int = 5
):

    try:
        async with httpx.AsyncClient(timeout=timeout, verify=False) as client:
            try:
                response = await client.head(url, headers=headers)
                print(f"[DEBUG] HEAD status: {response.status_code}")
            except Exception as e:
                print(f"[DEBUG] HEAD failed, trying GET... Reason: {str(e)}")
                response = await client.get(url, headers=headers)
                print(f"[DEBUG] GET status: {response.status_code}")

        if response.status_code in [401, 403]:
            raise Exception("Authentication failed (401/403)")

        print("[SUCCESS] Endpoint is reachable")
        return True

    except httpx.ConnectError:
        raise Exception("Endpoint not reachable (connection failed)")
    except httpx.TimeoutException:
        raise Exception("Endpoint timeout")
    except Exception as e:
        raise Exception(f"Accessibility check failed: {str(e)}")


async def validate_mcp_async(
    mcp_config: Dict[str, Any],
    runtime_context: Dict[str, Any],
    db_pool 
):

    errors = []
    warnings = []

    deployment = mcp_config.get("deployment", {})
    agent_mcp = deployment.get("agentAsMCP", {})

    if not agent_mcp.get("enabled"):
        raise Exception("agentAsMCP.enabled must be true")

    url = runtime_context.get("full_url")

    if not url:
        raise Exception("runtime_context.full_url is required for MCP validation")

    server = agent_mcp.get("server", {})
    auth_config = server.get("authentication", {})

    auth_enabled = auth_config.get("enabled", False)
    auth_type = auth_config.get("type")
    auth_ref_id = auth_config.get("auth_ref_id")

    headers = {}

    if auth_enabled:
        if not auth_type:
            raise Exception("authentication.type is required when authentication is enabled")

        if auth_type not in ["jwt", "apiKey", "oauth", "basic"]:
            raise Exception(f"Unsupported authentication type: {auth_type}")

        if not auth_ref_id:
            raise Exception("auth_ref_id is required when authentication is enabled")

        auth_record = await get_agent_authentication_by_id(db_pool, auth_ref_id)

        if not auth_record:
            raise Exception(f"Authentication config not found for id {auth_ref_id}")

        token = auth_record.get("token")

        if not token:
            raise Exception("Authentication record missing token")

        headers = {
            "Authorization": f"Bearer {token}"
        }


    timeout_config = server.get("timeout", {})
    connect_timeout = timeout_config.get("connect_seconds", 5)
    read_timeout = timeout_config.get("read_seconds", 30)

    timeout = httpx.Timeout(
        connect=connect_timeout,
        read=read_timeout,
        write=read_timeout,
        pool=connect_timeout
    )

    try:
        await check_endpoint_accessibility(url, headers, timeout=connect_timeout)
    except Exception as e:
        warnings.append(str(e))

    try:

        def client_factory(**kwargs):
            return httpx.AsyncClient(
                headers={
                    **headers,
                    "Accept": "text/event-stream"
                },
                timeout=timeout,
                verify=False
            )

        transport = StreamableHttpTransport(
            url=url,
            httpx_client_factory=client_factory
        )

        async with Client(transport) as client:

            await client.initialize()

            tools_response = await client.list_tools()

            tools: List[Dict[str, Any]] = [
                {
                    "name": t.name,
                    "description": getattr(t, "description", None)
                }
                for t in tools_response
            ]

            if not tools:
                warnings.append("No tools returned by MCP server")

            return {
                "valid_mcp": True,
                "errors": errors,
                "warnings": warnings,
                "mcp_endpoint": url,
                "tool_count": len(tools),
                "tools": tools
            }

    except Exception as e:
        traceback.print_exc()
        raise Exception(f"MCP validation failed: {str(e)}")


def validate_mcp_service(
    mcp_config: Dict[str, Any],
    runtime_context: Dict[str, Any]
):
    return asyncio.run(validate_mcp_async(mcp_config, runtime_context))
