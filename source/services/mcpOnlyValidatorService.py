import asyncio
import json
import re
from typing import Dict, Any, List

import httpx

from services.agentAuthenticationServicegraphql import get_auth_by_agent_name
from services.logging.validatorLogger import validator_logger


class NormalizedTool:
    def __init__(self, tool_data: Dict[str, Any]):
        self.name = tool_data.get("name")
        self.description = tool_data.get("description")
        self.inputSchema = (
            tool_data.get("inputSchema")
            or tool_data.get("input_schema")
            or {}
        )


def normalize_tool_list_from_jsonrpc(data: Dict[str, Any]) -> List[NormalizedTool]:
    raw_tools = (
        data.get("result", {}).get("tools", [])
        if isinstance(data, dict)
        else []
    )

    return [
        NormalizedTool(t)
        for t in raw_tools
        if isinstance(t, dict)
    ]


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

    async with httpx.AsyncClient(
        timeout=10,
        verify=False,
        follow_redirects=True
    ) as client:
        response = await client.post(
            token_url,
            data=payload,
            auth=(client_id, client_secret),
            headers={
                "Content-Type": "application/x-www-form-urlencoded"
            }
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
                headers.update(json.loads(extra_headers))
            except Exception:
                raise Exception("Invalid headers format in DB")

    return headers


async def check_endpoint_accessibility(url: str, headers: Dict[str, str], timeout: int = 5):
    try:
        async with httpx.AsyncClient(
            timeout=timeout,
            verify=False,
            follow_redirects=False
        ) as client:
            try:
                response = await client.head(
                    url,
                    headers={
                        **headers,
                        "Accept": "application/json, text/event-stream"
                    }
                )

            except Exception:
                response = await client.get(
                    url,
                    headers={
                        **headers,
                        "Accept": "application/json, text/event-stream"
                    }
                )

        if response.status_code in [301, 302, 303, 307, 308]:
            raise Exception(f"Endpoint redirected to {response.headers.get('location')}")

        if response.status_code in [401, 403]:
            raise Exception("Authentication failed while accessing MCP endpoint")

        if response.status_code >= 500:
            raise Exception(f"MCP endpoint returned server error HTTP {response.status_code}")

        return True

    except httpx.ConnectError:
        raise Exception("Endpoint not reachable")
    except httpx.TimeoutException:
        raise Exception("Endpoint accessibility check timed out")
    except Exception as e:
        raise Exception(f"Accessibility check failed: {str(e)}")


def infer_mcp_runtime_type(tools_response: list) -> Dict[str, Any]:
    agent_patterns = [
        r"\bagent\b",
        r"\bassistant\b",
        r"\bcopilot\b",
        r"\bautonomous\b",
        r"\bworkflow\b",
        r"\borchestrator\b",
        r"\borchestrat(e|es|ion|or)\b",
        r"\bplanner\b",
        r"\btracker[_\- ]?id\b",
        r"\btask[_\- ]?id\b",
        r"\bjob[_\- ]?id\b",
        r"\brun[_\- ]?id\b",
        r"\bexecution[_\- ]?id\b",
        r"\bsession[_\- ]?id\b",
        r"\bartifact[_\- ]?generation\b",
        r"\bapp[_\- ]?logic[_\- ]?miner\b",
        r"\bgenerate\b",
        r"\bgeneration\b",
        r"\bdraft\b",
        r"\bapproval\b",
        r"\breview\b",
    ]

    stateful_patterns = [
        r"\bcreate\b",
        r"\bdelete\b",
        r"\bupdate\b",
        r"\badd\b",
        r"\bupload\b",
        r"\bdeploy\b",
        r"\bpublish\b",
        r"\bsend\b",
        r"\bsubmit\b",
        r"\bapprove\b",
        r"\breject\b",
        r"\bstart\b",
        r"\bstop\b",
        r"\brestart\b",
    ]

    mcp_patterns = [
        r"\bresources/list\b",
        r"\bresources/read\b",
        r"\bprompts/list\b",
        r"\btools/list\b",
        r"\bdatabase\b",
        r"\btable\b",
        r"\bfile\b",
        r"\bdocument\b",
        r"\brecord\b",
        r"\bmetadata\b",
        r"\bcalculate\b",
        r"\bconvert\b",
        r"\bvalidate\b",
        r"\bparse\b",
        r"\bformat\b",
        r"\btransform\b",
        r"\bget\b",
        r"\bfetch\b",
        r"\blist\b",
        r"\bread\b",
        r"\bretrieve\b",
        r"\blookup\b",
        r"\bdescribe\b",
        r"\bsearch\b",
        r"\bquery\b",
        r"\bfind\b",
        r"\bfilter\b",
        r"\bstatus\b",
        r"\bhealth\b",
        r"\binfo\b",
        r"\bversion\b",
        r"\bcapabilities\b",
    ]

    agent_matches = []
    stateful_matches = []
    mcp_matches = []

    for tool in tools_response:
        tool_name = getattr(tool, "name", "") or ""
        description = getattr(tool, "description", "") or ""

        input_schema = (
            getattr(tool, "inputSchema", None)
            or getattr(tool, "input_schema", None)
            or {}
        )

        combined = f"{tool_name} {description} {json.dumps(input_schema, default=str)}".lower()

        for pattern in agent_patterns:
            if re.search(pattern, combined):
                agent_matches.append({
                    "tool": tool_name,
                    "pattern": pattern,
                    "category": "agent_behavior"
                })

        for pattern in stateful_patterns:
            if re.search(pattern, combined):
                stateful_matches.append({
                    "tool": tool_name,
                    "pattern": pattern,
                    "category": "stateful_behavior"
                })

        for pattern in mcp_patterns:
            if re.search(pattern, combined):
                mcp_matches.append({
                    "tool": tool_name,
                    "pattern": pattern,
                    "category": "mcp_utility"
                })

    has_agent_behavior = bool(agent_matches)
    has_stateful_behavior = bool(stateful_matches)
    has_mcp_behavior = bool(mcp_matches)

    if has_agent_behavior and has_stateful_behavior:
        inferred_type = "AgentAsMCP"
        confidence = "high"

    elif has_agent_behavior:
        inferred_type = "PossiblyAgentAsMCP"
        confidence = "medium"

    elif has_mcp_behavior:
        inferred_type = "MCP"
        confidence = "high"

    else:
        inferred_type = "Unknown"
        confidence = "low"

    return {
        "inferred_runtime_type": inferred_type,
        "confidence": confidence,
        "has_agent_behavior": has_agent_behavior,
        "has_stateful_behavior": has_stateful_behavior,
        "has_mcp_behavior": has_mcp_behavior,
        "agent_matches": agent_matches[:20],
        "stateful_matches": stateful_matches[:20],
        "mcp_matches": mcp_matches[:20],
    }


async def try_fastmcp_client(url: str, headers: Dict, timeout: httpx.Timeout):
    from services.mcpOnlyToolCallerService import (
        call_first_working_tool_with_dummy_data,
        call_capability_prompt_tool
    )

    try:
        from fastmcp import Client
        from fastmcp.client.transports import StreamableHttpTransport
    except ImportError:
        raise Exception("fastmcp package is not installed")

    def client_factory(**kwargs):
        return httpx.AsyncClient(
            headers={
                "Accept": "application/json, text/event-stream",
                **headers
            },
            timeout=timeout,
            verify=False,
            follow_redirects=False
        )

    transport = StreamableHttpTransport(
        url=url,
        httpx_client_factory=client_factory
    )

    async with Client(transport) as client:
        await client.initialize()

        tools_response = await client.list_tools()

        tool_call_results = await call_first_working_tool_with_dummy_data(
            client,
            tools_response
        )

        capability_prompt_test = await call_capability_prompt_tool(
            client,
            tools_response
        )

        return (
            tools_response,
            tool_call_results,
            capability_prompt_test,
            "fastmcp"
        )


async def try_official_mcp_sdk(url: str, headers: Dict, timeout: httpx.Timeout):
    from services.mcpOnlyToolCallerService import (
        call_first_working_tool_with_dummy_data,
        call_capability_prompt_tool
    )

    try:
        from mcp.client.session import ClientSession
        from mcp.client.streamable_http import streamablehttp_client
    except ImportError:
        raise Exception("official mcp package is not installed")

    async with streamablehttp_client(
        url=url,
        headers={
            **headers,
            "Accept": "application/json, text/event-stream"
        },
        timeout=timeout.read
    ) as (
        read_stream,
        write_stream,
        _
    ):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()

            tools_result = await session.list_tools()
            tools_response = getattr(tools_result, "tools", [])

            tool_call_results = await call_first_working_tool_with_dummy_data(
                session,
                tools_response
            )

            capability_prompt_test = await call_capability_prompt_tool(
                session,
                tools_response
            )

            return (
                tools_response,
                tool_call_results,
                capability_prompt_test,
                "mcp-official-sdk"
            )


async def call_tools_with_dummy_data_jsonrpc(
    url: str,
    headers: Dict,
    timeout: httpx.Timeout,
    tools_response: list
) -> List[Dict]:
    from services.mcpOnlyToolCallerService import (
        generate_dummy_args,
        is_potentially_dangerous_tool,
        sort_tools_for_safe_validation,
        detect_tool_business_error
    )

    results = []
    tools_response = sort_tools_for_safe_validation(tools_response)

    async with httpx.AsyncClient(
        timeout=timeout,
        verify=False,
        follow_redirects=False
    ) as client:
        for tool in tools_response:
            tool_name = getattr(tool, "name", None)

            if not tool_name:
                continue

            dummy_args = generate_dummy_args(tool)

            tool_result = {
                "tool": tool_name,
                "dummy_args": dummy_args,
                "status": None,
                "business_status": None,
                "response": None,
                "error": None,
                "business_error": None,
            }

            if is_potentially_dangerous_tool(tool_name):
                tool_result["status"] = "skipped"
                tool_result["business_status"] = "not_executed"
                tool_result["error"] = "Skipped potentially state-changing tool"
                results.append(tool_result)
                continue

            try:
                payload = {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {
                        "name": tool_name,
                        "arguments": dummy_args
                    }
                }

                response = await client.post(
                    url,
                    json=payload,
                    headers={
                        **headers,
                        "Content-Type": "application/json",
                        "Accept": "application/json, text/event-stream"
                    }
                )

                data = response.json()

                if "error" in data:
                    tool_result["status"] = "error"
                    tool_result["business_status"] = "not_executed"
                    tool_result["error"] = str(data["error"])
                    results.append(tool_result)
                    continue

                content = data.get("result", {}).get("content", [])

                response_texts = [
                    c.get("text", repr(c))
                    for c in content
                    if isinstance(c, dict)
                ]

                business_error = detect_tool_business_error(response_texts)

                tool_result["status"] = "success"
                tool_result["response"] = response_texts

                if business_error:
                    tool_result["business_status"] = "error"
                    tool_result["business_error"] = business_error
                else:
                    tool_result["business_status"] = "success"

                results.append(tool_result)
                break

            except Exception as e:
                tool_result["status"] = "error"
                tool_result["business_status"] = "not_executed"
                tool_result["error"] = str(e)
                results.append(tool_result)
                continue

    return results


async def call_capability_prompt_tool_jsonrpc(
    url: str,
    headers: Dict,
    timeout: httpx.Timeout,
    tools_response: list
) -> Dict[str, Any]:
    from services.mcpOnlyToolCallerService import (
        generate_dummy_args,
        is_potentially_dangerous_tool,
        is_chat_like_tool,
        inject_capability_prompt,
        sort_tools_for_safe_validation,
        detect_tool_business_error
    )

    tools_response = sort_tools_for_safe_validation(tools_response)

    async with httpx.AsyncClient(
        timeout=timeout,
        verify=False,
        follow_redirects=False
    ) as client:
        for tool in tools_response:
            tool_name = getattr(tool, "name", None)

            if not tool_name:
                continue

            if is_potentially_dangerous_tool(tool_name):
                continue

            if not is_chat_like_tool(tool_name):
                continue

            dummy_args = generate_dummy_args(tool)
            dummy_args = inject_capability_prompt(dummy_args)

            result = {
                "attempted": True,
                "tool": tool_name,
                "dummy_args": dummy_args,
                "status": None,
                "business_status": None,
                "response": None,
                "error": None,
                "business_error": None,
            }

            try:
                payload = {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {
                        "name": tool_name,
                        "arguments": dummy_args
                    }
                }

                response = await client.post(
                    url,
                    json=payload,
                    headers={
                        **headers,
                        "Content-Type": "application/json",
                        "Accept": "application/json, text/event-stream"
                    }
                )

                data = response.json()

                if "error" in data:
                    result["status"] = "error"
                    result["business_status"] = "not_executed"
                    result["error"] = str(data["error"])
                    return result

                content = data.get("result", {}).get("content", [])

                response_texts = [
                    c.get("text", repr(c))
                    for c in content
                    if isinstance(c, dict)
                ]

                business_error = detect_tool_business_error(response_texts)

                result["status"] = "success"
                result["response"] = response_texts

                if business_error:
                    result["business_status"] = "error"
                    result["business_error"] = business_error
                else:
                    result["business_status"] = "success"

                return result

            except Exception as e:
                result["status"] = "error"
                result["business_status"] = "not_executed"
                result["error"] = str(e)
                return result

    return {
        "attempted": False,
        "tool": None,
        "status": "skipped",
        "reason": "No safe chat-like MCP tool found"
    }


async def try_raw_sse(url: str, headers: Dict, timeout: httpx.Timeout):
    async with httpx.AsyncClient(
        timeout=timeout,
        verify=False,
        follow_redirects=False
    ) as client:
        init_payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {
                    "name": "mcp-validator",
                    "version": "1.0"
                }
            }
        }

        init_response = await client.post(
            url,
            json=init_payload,
            headers={
                **headers,
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream"
            }
        )

        if init_response.status_code not in [200, 202]:
            raise Exception(f"SSE initialize failed: HTTP {init_response.status_code}")

        tools_payload = {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/list",
            "params": {}
        }

        tools_response_http = await client.post(
            url,
            json=tools_payload,
            headers={
                **headers,
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream"
            }
        )

        if tools_response_http.status_code != 200:
            raise Exception(f"SSE tools/list failed: HTTP {tools_response_http.status_code}")

        data = tools_response_http.json()

        if "error" in data:
            raise Exception(f"SSE tools/list error: {data['error']}")

        tools_list = normalize_tool_list_from_jsonrpc(data)

    tool_call_results = await call_tools_with_dummy_data_jsonrpc(
        url,
        headers,
        timeout,
        tools_list
    )

    capability_prompt_test = await call_capability_prompt_tool_jsonrpc(
        url,
        headers,
        timeout,
        tools_list
    )

    return (
        tools_list,
        tool_call_results,
        capability_prompt_test,
        "raw-sse-jsonrpc"
    )


async def try_bare_jsonrpc(url: str, headers: Dict, timeout: httpx.Timeout):
    async with httpx.AsyncClient(
        timeout=timeout,
        verify=False,
        follow_redirects=False
    ) as client:
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/list",
            "params": {}
        }

        response = await client.post(
            url,
            json=payload,
            headers={
                **headers,
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream"
            }
        )

        if response.status_code != 200:
            raise Exception(f"Bare JSON-RPC tools/list failed: HTTP {response.status_code}")

        data = response.json()

        if "error" in data:
            raise Exception(f"Bare JSON-RPC error: {data['error']}")

        tools_list = normalize_tool_list_from_jsonrpc(data)

        if not tools_list:
            raise Exception("No tools returned via bare JSON-RPC")

    tool_call_results = await call_tools_with_dummy_data_jsonrpc(
        url,
        headers,
        timeout,
        tools_list
    )

    capability_prompt_test = await call_capability_prompt_tool_jsonrpc(
        url,
        headers,
        timeout,
        tools_list
    )

    return (
        tools_list,
        tool_call_results,
        capability_prompt_test,
        "bare-jsonrpc"
    )


async def try_mcp_strategies(url: str, headers: Dict, timeout: httpx.Timeout):
    strategies = [
        ("fastmcp", try_fastmcp_client),
        ("mcp-official-sdk", try_official_mcp_sdk),
        ("raw-sse-jsonrpc", try_raw_sse),
        ("bare-jsonrpc", try_bare_jsonrpc),
    ]

    attempt_log = []

    for strategy_name, strategy_fn in strategies:
        try:
            (
                tools_response,
                tool_call_results,
                capability_prompt_test,
                resolved_name
            ) = await strategy_fn(url, headers, timeout)

            attempt_log.append({
                "strategy": strategy_name,
                "status": "success"
            })

            return (
                tools_response,
                tool_call_results,
                capability_prompt_test,
                resolved_name,
                attempt_log
            )

        except Exception as e:
            attempt_log.append({
                "strategy": strategy_name,
                "status": "failed",
                "reason": str(e)
            })

    raise Exception(
        "All MCP connection strategies failed"
    )


async def validate_mcp_async(
    mcp_config: Dict[str, Any],
    runtime_context: Dict[str, Any],
    db_pool
):
    errors = []
    warnings = []
    suggestions = []

    tools_response = []
    tool_call_results = []
    capability_prompt_test = None
    strategy_used = None
    attempt_log = []

    try:
        deployment = mcp_config.get("deployment", {})
        agent_mcp = deployment.get("agentAsMCP", {})

        if not agent_mcp.get("enabled"):
            errors.append("agentAsMCP.enabled must be true")
            suggestions.append("Set deployment.agentAsMCP.enabled to true")
            return {
                "valid_mcp": False,
                "errors": errors,
                "warnings": warnings,
                "suggestions": suggestions,
                "mcp_endpoint": runtime_context.get("full_url"),
                "tool_count": 0,
                "tools": [],
                "tool_call_validated": False,
                "tool_business_validated": False,
                "tool_call_results": [],
                "capability_prompt_test": None,
                "mcp_strategy_used": None,
                "mcp_strategy_attempts": [],
                "runtime_type_analysis": None,
            }

        url = runtime_context.get("full_url")
        agent_name = runtime_context.get("agent_name")

        if not url:
            errors.append("runtime_context.full_url is required")
            suggestions.append("Check manifest base_url and route")
            return {
                "valid_mcp": False,
                "errors": errors,
                "warnings": warnings,
                "suggestions": suggestions,
                "mcp_endpoint": None,
                "tool_count": 0,
                "tools": [],
                "tool_call_validated": False,
                "tool_business_validated": False,
                "tool_call_results": [],
                "capability_prompt_test": None,
                "mcp_strategy_used": None,
                "mcp_strategy_attempts": [],
                "runtime_type_analysis": None,
            }

        validator_logger.info(f"Starting MCP async validation, url={url}")

        server = agent_mcp.get("server", {})
        auth_config = server.get("authentication", {})

        headers = {}

        config_headers = auth_config.get("headers", {})

        if config_headers and isinstance(config_headers, dict):
            headers.update(config_headers)

        auth_enabled = auth_config.get("enabled", False)
        auth_type = auth_config.get("type")

        if auth_enabled:
            validator_logger.debug(f"Authentication enabled, type={auth_type}")
            if not auth_type:
                errors.append("authentication.type is required when authentication is enabled")
                suggestions.append("Set authentication.type to jwt, bearer, api_key, or oauth")
            else:
                auth_type = auth_type.lower()

                if auth_type not in ["jwt", "bearer", "api_key", "oauth"]:
                    errors.append(f"Unsupported authentication type: {auth_type}")
                    suggestions.append("Supported authentication types are jwt, bearer, api_key, oauth")

                else:
                    auth_record = await get_auth_by_agent_name(
                        db_pool,
                        agent_name
                    )

                    if not auth_record:
                        warnings.append(f"No auth config found for agent: {agent_name}")

                    else:
                        try:
                            db_headers = await build_mcp_auth_headers(
                                auth_type,
                                auth_record
                            )

                            headers.update(db_headers)

                        except Exception as e:
                            validator_logger.error(f"Auth setup failed: {str(e)}")
                            errors.append(f"Authentication setup failed: {str(e)}")
                            suggestions.append("Check stored auth configuration for this agent")

        if errors:
            return {
                "valid_mcp": False,
                "errors": errors,
                "warnings": warnings,
                "suggestions": suggestions,
                "mcp_endpoint": url,
                "tool_count": 0,
                "tools": [],
                "tool_call_validated": False,
                "tool_business_validated": False,
                "tool_call_results": [],
                "capability_prompt_test": None,
                "mcp_strategy_used": None,
                "mcp_strategy_attempts": [],
                "runtime_type_analysis": None,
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
            validator_logger.info(f"Checking endpoint accessibility: {url}")
            await check_endpoint_accessibility(
                url,
                headers,
                timeout=connect_timeout
            )

        except Exception as e:
            validator_logger.warning(f"Accessibility warning: {str(e)}")
            warnings.append(str(e))
            suggestions.append("Verify MCP endpoint URL, auth headers, and network accessibility")

        try:
            validator_logger.debug("Attempting MCP connection strategies")
            (
                tools_response,
                tool_call_results,
                capability_prompt_test,
                strategy_used,
                attempt_log
            ) = await try_mcp_strategies(
                url,
                headers,
                timeout
            )
            validator_logger.info(f"MCP strategy succeeded: {strategy_used}")

        except Exception as e:
            validator_logger.warning(f"All MCP strategies failed: {str(e)}")
            errors.append(str(e))
            suggestions.append(
                "Ensure the endpoint supports MCP tools/list using Streamable HTTP, SSE JSON-RPC, or bare JSON-RPC"
            )

            return {
                "valid_mcp": False,
                "errors": errors,
                "warnings": warnings,
                "suggestions": suggestions,
                "mcp_endpoint": url,
                "tool_count": 0,
                "tools": [],
                "tool_call_validated": False,
                "tool_business_validated": False,
                "tool_call_results": [],
                "capability_prompt_test": None,
                "mcp_strategy_used": None,
                "mcp_strategy_attempts": attempt_log,
                "runtime_type_analysis": None,
            }

        runtime_type_analysis = infer_mcp_runtime_type(
            tools_response
        )

        tools = [
            {
                "name": getattr(t, "name", None),
                "description": getattr(t, "description", None)
            }
            for t in tools_response
        ]

        if not tools:
            warnings.append("No tools returned by MCP server")
            suggestions.append("Expose at least one MCP tool from the server")

        validator_logger.info(f"MCP tools discovered: count={len(tools)}")

        has_successful_tool_call = any(
            r.get("status") == "success"
            for r in tool_call_results
        )

        has_business_success = any(
            r.get("business_status") == "success"
            for r in tool_call_results
        )

        validator_logger.info(
            f"Tool call validation: successful={has_successful_tool_call}, "
            f"business_success={has_business_success}"
        )

        if not has_successful_tool_call:
            warnings.append("tools/list succeeded, but no safe tool call succeeded")
            suggestions.append("Ensure at least one safe read-only MCP tool can be called with dummy data")

        valid_mcp = len(errors) == 0
        validator_logger.info(
            f"MCP async validation complete: valid={valid_mcp}, strategy={strategy_used}"
        )

        return {
            "valid_mcp": valid_mcp,
            "errors": errors,
            "warnings": warnings,
            "suggestions": suggestions,
            "mcp_endpoint": url,
            "tool_count": len(tools),
            "tools": tools,
            "tool_call_validated": has_successful_tool_call,
            "tool_business_validated": has_business_success,
            "tool_call_results": tool_call_results,
            "capability_prompt_test": capability_prompt_test,
            "mcp_strategy_used": strategy_used,
            "mcp_strategy_attempts": attempt_log,
            "runtime_type_analysis": runtime_type_analysis,
        }

    except Exception as e:
        validator_logger.error(f"Unexpected MCP validation failure: {str(e)}")
        return {
            "valid_mcp": False,
            "errors": [f"Unexpected MCP validation failure: {str(e)}"],
            "warnings": warnings,
            "suggestions": [
                "Check server logs and validate MCP manifest configuration"
            ],
            "mcp_endpoint": runtime_context.get("full_url"),
            "tool_count": 0,
            "tools": [],
            "tool_call_validated": False,
            "tool_business_validated": False,
            "tool_call_results": tool_call_results,
            "capability_prompt_test": capability_prompt_test,
            "mcp_strategy_used": strategy_used,
            "mcp_strategy_attempts": attempt_log,
            "runtime_type_analysis": None,
        }


def validate_mcp_service(
    mcp_config: Dict[str, Any],
    runtime_context: Dict[str, Any],
    db_pool
):
    return asyncio.run(
        validate_mcp_async(
            mcp_config,
            runtime_context,
            db_pool
        )
    )
