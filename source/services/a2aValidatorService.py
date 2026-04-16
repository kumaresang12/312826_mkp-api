import httpx
import traceback
from typing import Dict, Any

from services.mcpValidatorService import build_mcp_auth_headers
from services.agentAuthenticationServicegraphql import get_auth_by_agent_name


# -------------------- AUTH EXTRACTION --------------------
def extract_auth(agent_card: Dict[str, Any]):
    security = agent_card.get("security", [])
    schemes = agent_card.get("securitySchemes", {})

    if not security:
        return {"auth_required": False}

    auth_name = list(security[0].keys())[0]
    scheme = schemes.get(auth_name, {})

    return {
        "auth_required": True,
        "type": scheme.get("type"),
        "scheme": scheme.get("scheme"),
        "name": auth_name
    }


# -------------------- AUTH HEADER BUILDER --------------------
async def build_auth_headers(agent_card, agent_name, db_pool):

    auth_info = extract_auth(agent_card)

    if not auth_info.get("auth_required"):
        return {}

    if not agent_name:
        raise Exception("agent_name is required for authentication resolution")

    auth_record = await get_auth_by_agent_name(db_pool, agent_name)

    if not auth_record:
        raise Exception(f"No auth config found for agent: {agent_name}")

    db_auth_type = auth_record.get("auth_type")
    if not db_auth_type:
        raise Exception("auth_type missing in auth record")

    db_auth_type = db_auth_type.lower()

    # Validate compatibility
    if auth_info.get("scheme") == "bearer":
        if db_auth_type not in ["jwt", "oauth"]:
            raise Exception("Bearer scheme must map to jwt or oauth")

    elif auth_info.get("type") == "apiKey":
        if db_auth_type != "apikey":
            raise Exception("API key mismatch with DB")

    else:
        raise Exception(f"Unsupported auth type from agent card: {auth_info}")

    headers = await build_mcp_auth_headers(db_auth_type, auth_record)
    return headers


# -------------------- BUILD HEADERS FROM DB (NEW) --------------------
async def build_headers_from_db(agent_name, db_pool):
    if not agent_name:
        return {}

    auth_record = await get_auth_by_agent_name(db_pool, agent_name)

    if not auth_record:
        return {}

    db_auth_type = auth_record.get("auth_type", "").lower()

    headers = await build_mcp_auth_headers(db_auth_type, auth_record)
    return headers

# -------------------- SAFE RESPONSE PARSER --------------------
def parse_response(res, warnings):
    content_type = res.headers.get("content-type", "")

    # HTTP errors
    if res.status_code >= 400:
        raise Exception(f"HTTP error {res.status_code}: {res.text}")

    # Streaming response (SSE)
    if "text/event-stream" in content_type:
        warnings.append("Streaming (SSE) agent detected")
        return {"type": "stream"}

    # Try JSON
    try:
        return {"type": "json", "data": res.json()}
    except Exception:
        return {"type": "text", "data": res.text}


# -------------------- MAIN VALIDATION --------------------
async def validate_a2a_async(
    a2a_config: Dict[str, Any],
    runtime_context: Dict[str, Any],
    db_pool
):

    errors = []
    warnings = []

    try:
        base_url = runtime_context.get("base_url")
        agent_name = runtime_context.get("agent_name")
        server = (
            a2a_config.get("deployment", {})
            .get("agentAsA2A", {})
            .get("server", {})
        )

        if not server:
            raise Exception("Invalid A2A server configuration")

        rpc_path = server.get("rpc_path")
        agent_card_path = server.get("agent_card_path")

        if not rpc_path:
            raise Exception("rpc_path is required")

        if not agent_card_path:
            raise Exception("agent_card_path is required")

        if not rpc_path.startswith("/"):
            rpc_path = "/" + rpc_path

        if not agent_card_path.startswith("/"):
            agent_card_path = "/" + agent_card_path

        rpc_url = f"{base_url.rstrip('/')}{rpc_path}"
        fallback_rpc_url = base_url.rstrip("/") + "/"
        agent_card_url = f"{base_url.rstrip('/')}{agent_card_path}"

        timeout_config = server.get("timeout", {})
        timeout = httpx.Timeout(
            connect=timeout_config.get("connect_seconds", 5),
            read=timeout_config.get("read_seconds", 30),
            write=timeout_config.get("read_seconds", 30),
            pool=timeout_config.get("connect_seconds", 5),
        )

        headers = await build_headers_from_db(agent_name, db_pool)

        # -------------------- FETCH AGENT CARD --------------------
        async with httpx.AsyncClient(timeout=timeout, verify=False) as client:
            res = await client.get(agent_card_url, headers=headers)
            print("[DEBUG] Agent Card RAW response:", res.text)
            if res.status_code == 401:
                raise Exception("Unauthorized while fetching agent card")

            if res.status_code != 200:
                raise Exception(f"Agent card fetch failed: {res.status_code}")

            try:
                agent_card = res.json()
            except Exception:
                raise Exception(f"Agent card is not valid JSON: {res.text}")

            print("[DEBUG] Parsed Agent Card:", agent_card)

        if not agent_card.get("name"):
            raise Exception("Agent card missing 'name'")

        if not agent_card.get("capabilities"):
            raise Exception("Agent card missing 'capabilities'")

        if not agent_card.get("skills"):
            raise Exception("Agent card missing 'skills'")

        # -------------------- AUTH --------------------
        rpc_headers = headers.copy()
        rpc_headers["Content-Type"] = "application/json"
        async with httpx.AsyncClient(timeout=timeout, verify=False) as client:

            # -------------------- DESCRIBE AGENT --------------------
            describe_payload = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "describe_agent"
            }

            try:
                res = await client.post(rpc_url, json=describe_payload, headers=headers)

                # fallback if 404
                if res.status_code == 404:
                    warnings.append("RPC path failed, trying base URL")
                    res = await client.post(fallback_rpc_url, json=describe_payload, headers=rpc_headers)

                print("[DEBUG] describe_agent raw response:", res.text)

                parsed = parse_response(res, warnings)

                if parsed["type"] == "json":
                    resp_json = parsed["data"]

                    if resp_json.get("jsonrpc") != "2.0":
                        raise Exception("Invalid JSON-RPC response")

                    if "error" in resp_json:
                        if resp_json["error"].get("code") == -32601:
                            warnings.append("describe_agent not supported")
                        else:
                            raise Exception(f"JSON-RPC error: {resp_json['error']}")

                # streaming → OK, skip validation

            except Exception as e:
                raise Exception(f"describe_agent failed: {str(e)}")

            # -------------------- EXECUTE SKILL --------------------
            chat_status = None
            chat_response = None

            try:
                test_calls = (
                    a2a_config.get("validation", {})
                    .get("rpc_calls", [])
                )

                execute_call = next(
                    (c for c in test_calls if c.get("method") == "execute_skill"),
                    None
                )

                if execute_call:
                    payload = {
                        "jsonrpc": "2.0",
                        "id": 2,
                        "method": "execute_skill",
                        "params": execute_call.get("params", {})
                    }

                    res = await client.post(rpc_url, json=payload, headers=rpc_headers)

                    parsed = parse_response(res, warnings)

                    chat_status = res.status_code

                    if parsed["type"] == "json":
                        data = parsed["data"]
                        chat_response = str(data.get("result") or data.get("error"))

                    elif parsed["type"] == "stream":
                        chat_response = "Streaming response received"

                    else:
                        chat_response = parsed["data"]

                else:
                    warnings.append("No execute_skill test provided")
                    chat_status = 204

            except Exception as e:
                chat_status = 500
                chat_response = str(e)

        return {
            "valid_a2a": True,
            "errors": errors,
            "warnings": warnings,
            "rpc_endpoint": rpc_url,
            "agent_card": agent_card,
            "capabilities": agent_card.get("capabilities"),
            "chat_status": chat_status,
            "chat_response": chat_response
        }

    except Exception as e:
        traceback.print_exc()
        raise Exception(f"A2A validation failed: {str(e)}")
