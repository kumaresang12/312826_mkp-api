# mcpValidatorService.py

import asyncio
from typing import Dict, Any, List
import httpx
import traceback

from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport
from services.agentAuthenticationServicegraphql import get_auth_by_agent_name


async def check_endpoint_accessibility(
    url: str,
    headers: Dict[str, str],
    timeout: int = 5
):
    try:
        async with httpx.AsyncClient(timeout=timeout, verify=False) as client:
            try:
                response = await client.head(url, headers=headers)
            except Exception as e:
                response = await client.get(url, headers=headers)

        if response.status_code in [401, 403]:
            raise Exception("Authentication failed (401/403)")
        if response.status_code in [301, 302, 307, 308]:
            location = response.headers.get("location", "")

            if (
                "oauth" in location.lower()
                or "login" in location.lower()
                or "openid-connect" in location.lower()
                or "auth" in location.lower()
            ):
                return {
                    "success": True,
                    "http_status": response.status_code,
                    "redirect_detected": True,
                    "redirect_location": location,
                    "interactive_auth_required": True
                }
            raise Exception(f"Endpoint returned redirect HTTP {response.status_code}")
        if response.status_code >= 400:
            raise Exception(f"Endpoint returned HTTP {response.status_code}")
        return {
            "success": True,
            "http_status": response.status_code
        }

    except httpx.ConnectError:
        raise Exception("Endpoint not reachable (connection failed)")
    except httpx.TimeoutException:
        raise Exception("Endpoint timeout")
    except Exception as e:
        raise Exception(f"Accessibility check failed: {str(e)}")


async def fetch_oauth_token(auth_record):
    token_url = auth_record.get("token_endpoint")
    client_id = auth_record.get("client_id")
    client_secret = auth_record.get("client_secret")
    scope = auth_record.get("client_scope")

    if not token_url or not client_id or not client_secret:
        raise Exception("OAuth config must include token_url, client_id, client_secret")

    payload = {
        "grant_type": "client_credentials"
    }

    if scope:
        payload["scope"] = scope

    async with httpx.AsyncClient(timeout=10, verify=False) as client:
        response = await client.post(
            token_url,
            data=payload,
            auth=(client_id, client_secret),
            headers={"Content-Type": "application/x-www-form-urlencoded"}
        )

        if response.status_code != 200:
            raise Exception(f"OAuth token fetch failed: {response.text}")

        try:
            token_data = response.json()
        except Exception:
            raise Exception(f"Invalid OAuth response format: {response.text}")

        access_token = token_data.get("access_token")
        if not access_token:
            raise Exception("OAuth response missing access_token")

        return access_token


async def build_mcp_auth_headers(auth_type, auth_record):
    headers = {}

    if auth_type in ["jwt", "bearer"]:
        token = auth_record.get("token")
        if not token:
            raise Exception("JWT/Bearer token missing")
        headers["Authorization"] = f"Bearer {token}"

    elif auth_type == "api_key":
        token = auth_record.get("token")
        if not token:
            raise Exception("API key missing")
        header_name = auth_record.get("header_name", "x-api-key")
        headers[header_name] = token

    elif auth_type == "oauth":
        access_token = await fetch_oauth_token(auth_record)
        headers["Authorization"] = f"Bearer {access_token}"

    else:
        raise Exception(f"Unsupported authentication type: {auth_type}")

    extra_headers = auth_record.get("headers")

    if extra_headers:
        if isinstance(extra_headers, dict):
            headers.update(extra_headers)
        else:
            try:
                import json
                headers.update(json.loads(extra_headers))
            except Exception:
                raise Exception("Invalid headers format in DB")
    return headers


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
    agent_name = runtime_context.get("agent_name")

    headers = {}
    config_headers = auth_config.get("headers", {})
    if config_headers and isinstance(config_headers, dict):
        headers.update(config_headers)

    if auth_enabled:
        if not auth_type:
            raise Exception("authentication.type is required when authentication is enabled")

        auth_type = auth_type.lower()

        if auth_type not in ["jwt", "api_key", "oauth", "bearer"]:
            raise Exception(f"Unsupported authentication type: {auth_type}")


        auth_record = await get_auth_by_agent_name(db_pool, agent_name)
        if not auth_record:
            warnings.append(f"No auth config found for agent: {agent_name}")
        else:

            db_headers = await build_mcp_auth_headers(auth_type, auth_record)
            headers.update(db_headers)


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
                    "Accept": "text/event-stream",
                    **headers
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
