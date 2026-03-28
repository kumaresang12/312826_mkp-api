# mcpValidatorService.py

import asyncio
from typing import Dict, Any, List
import httpx
import traceback

from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport
from services.llmService import LLMAnalyzer


# -----------------------------------
# STEP 0: Endpoint Accessibility Check
# -----------------------------------
async def check_endpoint_accessibility(
    url: str,
    headers: Dict[str, str],
    timeout: int = 5
):
    print("\n[STEP 0] Checking endpoint accessibility...\n")
    print(f"[DEBUG] URL: {url}")
    print(f"[DEBUG] Headers: {headers}")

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


# -----------------------------------
# MAIN VALIDATOR
# -----------------------------------
async def validate_mcp_async(
    mcp_config: Dict[str, Any],
    runtime_context: Dict[str, Any]
):
    print("\n========== VALIDATING MCP AGENT ==========\n")

    errors = []
    warnings = []

    # -----------------------------
    # Validate MCP Enabled
    # -----------------------------
    deployment = mcp_config.get("deployment", {})
    agent_mcp = deployment.get("agentAsMCP", {})

    if not agent_mcp.get("enabled"):
        raise Exception("agentAsMCP.enabled must be true")

    # -----------------------------
    # Get URL from runtime_context
    # -----------------------------
    url = runtime_context.get("full_url")

    if not url:
        raise Exception("runtime_context.full_url is required for MCP validation")

    print(f"[DEBUG] MCP URL: {url}")

    # -----------------------------
    # Authentication (from MCP config)
    # -----------------------------
    server = agent_mcp.get("server", {})
    auth_config = server.get("authentication", {})

    auth_enabled = auth_config.get("enabled", False)

    headers = {}
    if auth_enabled:
        headers = auth_config.get("headers", {})

    print(f"[DEBUG] Auth enabled: {auth_enabled}")
    print(f"[DEBUG] Auth type: {auth_type}")
    print(f"[DEBUG] Headers: {headers}")

    if auth_enabled:
        if not auth_type:
            raise Exception("authentication.type is required when authentication is enabled")

        if auth_type not in ["jwt", "apiKey", "oauth", "basic"]:
            raise Exception(f"Unsupported authentication type: {auth_type}")

        if not headers or not isinstance(headers, dict):
            raise Exception("headers are required when authentication is enabled")

    # -----------------------------
    # Timeout Config
    # -----------------------------
    timeout_config = server.get("timeout", {})
    connect_timeout = timeout_config.get("connect_seconds", 5)
    read_timeout = timeout_config.get("read_seconds", 30)

    timeout = httpx.Timeout(
        connect=connect_timeout,
        read=read_timeout,
        write=read_timeout,
        pool=connect_timeout
    )

    # -----------------------------
    # STEP 0: Accessibility Check
    # -----------------------------
    try:
        await check_endpoint_accessibility(url, headers, timeout=connect_timeout)
    except Exception as e:
        print(f"[WARNING] Ignoring HTTP check failure: {str(e)}")
        warnings.append(str(e))

    # -----------------------------
    # STEP 1: FastMCP Connection
    # -----------------------------
    try:
        print("\n[STEP 1] Connecting using FastMCP client...\n")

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

            print("[DEBUG] Initializing MCP session...")
            await client.initialize()
            print("[SUCCESS] MCP initialized")

            # -------------------------
            # STEP 2: Fetch Tools
            # -------------------------
            print("\n[STEP 2] Fetching tools...\n")

            tools_response = await client.list_tools()

            tools: List[Dict[str, Any]] = [
                {
                    "name": t.name,
                    "description": getattr(t, "description", None)
                }
                for t in tools_response
            ]

            print(f"[DEBUG] Tools received: {len(tools)}")

            if not tools:
                warnings.append("No tools returned by MCP server")

            # -------------------------
            # STEP 3: LLM Analysis
            # -------------------------
            analysis = None
            recommendations = []

            try:
                print("\n[STEP 3] Running LLM analysis...\n")

                llm = LLMAnalyzer()

                llm_result = llm.analyze_manifest({
                    **mcp_config,
                    "_mcp_context": {
                        "endpoint": url,
                        "tools": tools,
                        "tool_count": len(tools)
                    }
                })

                analysis = llm_result.get("analysis")
                recommendations = llm_result.get("recommendations")

                print("[SUCCESS] LLM analysis completed")

            except Exception as e:
                print(f"[WARNING] LLM analysis failed: {str(e)}")
                warnings.append(f"LLM analysis failed: {str(e)}")

            # -------------------------
            # SUCCESS RESPONSE
            # -------------------------
            return {
                "valid_mcp": True,
                "errors": errors,
                "warnings": warnings,
                "mcp_endpoint": url,
                "tool_count": len(tools),
                "tools": tools,
                "analysis": analysis,
                "recommendations": recommendations
            }

    except Exception as e:
        print("[ERROR] MCP Validation failed")
        traceback.print_exc()
        raise Exception(f"MCP validation failed: {str(e)}")


# -----------------------------------
# Sync Wrapper
# -----------------------------------
def validate_mcp_service(
    mcp_config: Dict[str, Any],
    runtime_context: Dict[str, Any]
):
    print("[DEBUG] Running MCP validation (sync wrapper)")
    return asyncio.run(validate_mcp_async(mcp_config, runtime_context))
