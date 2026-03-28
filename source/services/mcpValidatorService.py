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
async def validate_mcp_async(manifest: Dict[str, Any]):
    print("\n========== VALIDATING MCP AGENT ==========\n")

    errors = []
    warnings = []

    deployment = manifest.get("deployment", {})
    agent_mcp = deployment.get("agentAsMCP", {})

    if not agent_mcp.get("enabled"):
        raise Exception("agentAsMCP.enabled must be true")

    # -----------------------------------
    # Extract Endpoint
    # -----------------------------------
    endpoint = agent_mcp.get("endpoint", {})
    server = agent_mcp.get("server", {})

    base_url = endpoint.get("base_url")
    route = endpoint.get("route")

    if not base_url or not route:
        raise Exception("agentAsMCP.endpoint.base_url and route are required")

    route = route if route.startswith("/") else f"/{route}"
    url = f"{base_url.rstrip('/')}{route}"

    print(f"[DEBUG] MCP URL: {url}")

    # -----------------------------------
    # Authentication
    # -----------------------------------
    auth_config = server.get("authentication", {})
    auth_enabled = auth_config.get("enabled", False)
    headers = auth_config.get("headers", {}) if auth_enabled else {}

    print(f"[DEBUG] Auth enabled: {auth_enabled}")
    print(f"[DEBUG] Headers: {headers}")

    if auth_enabled and not headers:
        raise Exception("Authentication enabled but no headers provided")

    # -----------------------------------
    # Timeout Config
    # -----------------------------------
    timeout_config = server.get("timeout", {})
    connect_timeout = timeout_config.get("connect_seconds", 5)
    read_timeout = timeout_config.get("read_seconds", 30)

    # ✅ FIX: Proper timeout object
    timeout = httpx.Timeout(
        connect=connect_timeout,
        read=read_timeout,
        write=read_timeout,
        pool=connect_timeout
    )

    # -----------------------------------
    # STEP 0: Accessibility
    # -----------------------------------
    try:
        await check_endpoint_accessibility(url, headers, timeout=connect_timeout)
    except Exception as e:
        print(f"[WARNING] Ignoring HTTP check failure: {str(e)}")
        warnings.append(str(e))

    # -----------------------------------
    # STEP 1: FastMCP Connection
    # -----------------------------------
    try:
        print("\n[STEP 1] Connecting using FastMCP client...\n")

        # ✅ CLIENT FACTORY (key fix)
        def client_factory(**kwargs):
            return httpx.AsyncClient(
                headers={
                    **headers,
                    "Accept": "text/event-stream"  # important for MCP
                },
                timeout=timeout,
                verify=False
            )

        # ✅ TRANSPORT (correct way)
        transport = StreamableHttpTransport(
            url=url,
            httpx_client_factory=client_factory
        )

        # ✅ CLIENT (correct usage)
        async with Client(transport) as client:

            print("[DEBUG] Initializing MCP session...")
            await client.initialize()
            print("[SUCCESS] MCP initialized")

            # -------------------------
            # FETCH TOOLS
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
            # STEP 3: LLM ANALYSIS
            # -------------------------
            analysis = None
            recommendations = []

            try:
                print("\n[STEP 3] Running LLM analysis...\n")

                llm = LLMAnalyzer()

                llm_result = llm.analyze_manifest({
    **manifest,   # ✅ flatten manifest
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
def validate_mcp_service(manifest: Dict[str, Any]):
    print("[DEBUG] Running MCP validation (sync wrapper)")
    return asyncio.run(validate_mcp_async(manifest))
