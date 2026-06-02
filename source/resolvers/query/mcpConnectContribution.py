import base64
import asyncio
import json
import os
from datetime import timedelta
import httpx
import requests
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
from mcp.client.sse import sse_client
from schemas.graphql.mcpConnectContributionSchema import McpConnectContributionData, McpConnectContributionOutput, McpConnectToolItem
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR
from services.languageTranslationService import get_agents

@require_roles_with_response(McpConnectContributionOutput, ADMIN, CONTRIBUTOR)
async def mcp_connect_contribution(root, info, **kwargs):
    try:
        payload = kwargs
        url = (payload.get("url") or "").strip()
        transport = (payload.get("transport") or "").strip().lower()
        auth_type = (payload.get("authentication_type") or "none").strip().lower()
        auth_details = payload.get("auth_details") or {}
        custom_headers = payload.get("custom_headers") or {}
        connection_settings = payload.get("connection_settings") or {}
        env_values = payload.get("env_values") or {}
        
        if not url:
            return McpConnectContributionOutput(
                status="failed",
                status_message="MCP URL is required",
                data=McpConnectContributionData(tool_details=[]),
            )

        headers = {}

        if isinstance(custom_headers, str):
            try:
                custom_headers = json.loads(custom_headers) if custom_headers.strip() else {}
            except json.JSONDecodeError as exc:
                raise ValueError("custom_headers must be a valid JSON object string") from exc

        if not isinstance(custom_headers, dict):
            raise ValueError("custom_headers must be a JSON object")
        if not isinstance(connection_settings, dict):
            raise ValueError("connection_settings must be a JSON object")
        if not isinstance(env_values, dict):
            raise ValueError("env_values must be a JSON object")

        resolved_env = { str(k): str(v) for k, v in env_values.items() }

        os.environ.update( resolved_env )

        def _resolve_env_value(value):
            if value is None:
                return None
            if str(value) in env_values:
                return env_values.get(str(value))
            env_value = os.getenv(str(value))
            return env_value if env_value is not None else value

        def _auth_value(key):
            if isinstance(auth_details, dict) and auth_details.get(key) is not None:
                return _resolve_env_value(auth_details.get(key))
            return None

        def _setting_value(*keys):
            for key in keys:
                if connection_settings.get(key) is not None:
                    return _resolve_env_value(connection_settings.get(key))
            return None

        def _to_timedelta(value, field_name):
            return value if value is None or isinstance(value, timedelta) else timedelta(seconds=float(value))

        # Authentication
        if auth_type == "bearer":
            token = _auth_value("token")
            header_name = _auth_value("header_name") or _auth_value("header") or "Authorization"
            prefix = _auth_value("prefix") or "Bearer"
            if not token:
                raise ValueError("token is required for bearer authentication")
            headers[str(header_name)] = f"{prefix} {token}"
        elif auth_type == "basic":
            username = _auth_value("username")
            password = _auth_value("password")
            if not username or not password:
                raise ValueError("username and password are required for basic authentication")
            basic_token = base64.b64encode(f"{username}:{password}".encode()).decode()
            headers["Authorization"] = f"Basic {basic_token}"
        elif auth_type == "api_key":
            key = _auth_value("api_key")
            header_name = _auth_value("header_name") or _auth_value("header") or "x-api-key"
            if not key:
                raise ValueError("api_key is required for api_key authentication")
            headers[str(header_name)] = str(key)
        elif auth_type in ("oauth2", "oauth2.0", "oauth"):
            token_endpoint = _auth_value("token_endpoint")
            client_id = _auth_value("client_id")
            client_secret = _auth_value("client_secret")
            scopes = auth_details.get("scopes") if isinstance(auth_details, dict) else None

            if not token_endpoint or not client_id or not client_secret:
                raise ValueError("token_endpoint, client_id and client_secret are required for oauth2 authentication")

            token_payload = {
                "grant_type": "client_credentials",
                "client_id": client_id,
                "client_secret": client_secret,
            }

            if scopes:
                token_payload["scope"] = " ".join(scopes) if isinstance(scopes, list) else str(scopes)

            token_response = requests.post(token_endpoint, data=token_payload, timeout=15)
            if token_response.status_code != 200:
                raise ValueError( f"Authentication failed: OAuth token request failed with status {token_response.status_code}. {token_response.text}" )

            token_json = token_response.json()
            access_token = token_json.get("access_token")
            if not access_token:
                raise ValueError("OAuth token response does not contain access_token")

            headers["Authorization"] = f"Bearer {access_token}"
        elif auth_type != "none":
            raise ValueError(f"Unsupported authentication_type: {auth_type}")

        headers.update({str(k): str(v) for k, v in resolved_env.items()})
        headers.update({str(k): str(v) for k, v in custom_headers.items()})

        client_timeout = _to_timedelta( _setting_value("timeout"), "timeout", )
        configured_sse_read_timeout = _to_timedelta( _setting_value("sse_read_timeout"), "sse_read_timeout", )
        max_connections = _setting_value("max_connections")
        retry_attempts = _setting_value("retry_attempts") or 0
        retry_delay = _setting_value("retry_delay") or 0
        retry_settings_provided = retry_attempts != 0 and retry_delay != 0

        if isinstance(retry_attempts, str):
            retry_attempts = int(retry_attempts.strip())
        if isinstance(retry_delay, str):
            retry_delay = float(retry_delay.strip())

        timeout = client_timeout if client_timeout is not None else timedelta(seconds=30)
        sse_read_timeout = configured_sse_read_timeout if configured_sse_read_timeout is not None else timedelta(minutes=5)

        def _httpx_client_factory(headers=None, timeout=None, auth=None):
            limits = (
                httpx.Limits(max_connections=max_connections)
                if max_connections is not None else httpx.Limits(max_connections=100)
            )
            return httpx.AsyncClient(
                headers=headers,
                timeout=timeout,
                auth=auth,
                limits=limits,
            )

        tools = []

        # Streamable http
        if transport in ("streamable-http", "http"):
            for attempt in range(retry_attempts + 1):
                try:
                    async with streamablehttp_client(
                        url=url,
                        headers=headers or None,
                        timeout=timeout,
                        sse_read_timeout=sse_read_timeout,
                        httpx_client_factory=_httpx_client_factory,
                    ) as (read_stream, write_stream, _):
                        async with ClientSession(
                            read_stream,
                            write_stream,
                        ) as session:
                            await session.initialize()
                            tools = (await session.list_tools()).tools
                    break
                except Exception as retry_error:
                    error = retry_error.exceptions[0] if hasattr(retry_error, "exceptions") else retry_error
                    if attempt >= retry_attempts:
                        if retry_settings_provided:
                            raise RuntimeError(f"Retry attempts exhausted ({retry_attempts}). {error}") from error
                        raise
                    if retry_delay > 0:
                        await asyncio.sleep(retry_delay)

        # Sse
        elif transport == "sse":
            for attempt in range(retry_attempts + 1):
                try:
                    async with sse_client(
                        url=url,
                        headers=headers or None,
                        timeout=timeout,
                        sse_read_timeout=sse_read_timeout,
                        httpx_client_factory=_httpx_client_factory,
                    ) as (read_stream, write_stream):
                        async with ClientSession(
                            read_stream,
                            write_stream,
                        ) as session:
                            await session.initialize()
                            tools = (await session.list_tools()).tools
                    break
                except Exception as retry_error:
                    error = retry_error.exceptions[0] if hasattr(retry_error, "exceptions") else retry_error
                    if attempt >= retry_attempts:
                        if retry_settings_provided:
                            raise RuntimeError(f"Retry attempts exhausted ({retry_attempts}). {error}") from error
                        raise
                    if retry_delay > 0:
                        await asyncio.sleep(retry_delay)
        else:
            raise ValueError(f"Unsupported transport type: {transport}")
        
        tools_dict = [
            {
                "name": getattr(tool, "name", ""),
                "description": getattr(tool, "description", None),
                "input_schema": getattr(tool, "inputSchema", None) or getattr(tool, "input_schema", None),
                "output_schema": getattr(tool, "outputSchema", None) or getattr(tool, "output_schema", None),
            }
            for tool in tools
        ]

        lang = kwargs.get("lang", "en-English")

        translated_tools = await get_agents(
            tools_dict,
            lang,
            ["name", "description"]
        )

        tool_details = [
            McpConnectToolItem(
                name=getattr(item, "name", ""),
                description=getattr(item, "description", None),
                input_schema=getattr(item, "input_schema", None),
                output_schema=getattr(item, "output_schema", None),
            )
            for item in translated_tools
        ]

        return McpConnectContributionOutput(
            status="success",
            status_message="MCP server tools fetched successfully",
            data=McpConnectContributionData(tool_details=tool_details),
        )

    except Exception as e:
        def _first_leaf_error(err):
            nested = getattr(err, "exceptions", None)
            if nested:
                return _first_leaf_error(nested[0])
            cause = getattr(err, "__cause__", None)
            if cause:
                return _first_leaf_error(cause)
            context = getattr(err, "__context__", None)
            if context:
                return _first_leaf_error(context)
            return str(err)

        details = _first_leaf_error(e) or str(e)
        details_lower = details.lower()

        if "retry attempts exhausted" in str(e).lower():
            status_message = str(e)
        elif any(k in details_lower for k in ("401", "403", "unauthorized", "forbidden")):
            status_message = "Unauthorized"
        elif any(k in details_lower for k in ("404", "not found", "invalid endpoint", "connect", "all connection attempts failed")):
            status_message = f"Could not connect to MCP server at '{url}'."
        elif "timeout" in details_lower or "cancelled" in details_lower or "taskgroup" in details_lower:
            status_message = "Timeout occurred. Increase `timeout` in connectionSettings."
        else:
            status_message = details

        return McpConnectContributionOutput(
            status="failed",
            status_message=f"Unable to fetch MCP tools: {status_message}",
            data=McpConnectContributionData(tool_details=[]),
        )
    

'''
query McpConnectContribution {
    mcpConnectContribution(
        mcpName: "GitHub MCP Server"
        url: "<mcp_server_url>"
        transport: "http"
        authenticationType: "oauth2"
        authDetails: {
            token_endpoint: "<oauth_token_url>"
            client_id: "<client_id_val>"
            client_secret: "<client_secret>"
            scopes: []
        }
        customHeaders: "{\"key\":\"value\"}"
        envValues: {
          key1: "<value1>"
          key2: "<value2>"
        }
        connectionSettings: {
          timeout: "10"
          sse_read_timeout: "10"
          max_connections: 100
          retry_attempts: 2
          retry_delay: 1
        }
      )
    ) {
        status
        statusMessage
        data {
            toolDetails {
                name
                description
                inputSchema
                outputSchema
            }
        }
    }
}
'''