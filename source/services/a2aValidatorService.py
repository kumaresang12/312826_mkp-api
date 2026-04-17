import httpx
import traceback
from typing import Dict, Any, List

from services.mcpValidatorService import build_mcp_auth_headers
from services.agentAuthenticationServicegraphql import get_auth_by_agent_name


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


async def build_headers_from_db(agent_name, db_pool):
    if not agent_name:
        return {}

    auth_record = await get_auth_by_agent_name(db_pool, agent_name)

    if not auth_record:
        return {}

    db_auth_type = auth_record.get("auth_type", "").lower()

    headers = await build_mcp_auth_headers(db_auth_type, auth_record)
    return headers

def parse_response(res, warnings):
    content_type = res.headers.get("content-type", "")

    if res.status_code >= 400:
        raise Exception(f"HTTP error {res.status_code}: {res.text}")

    if "text/event-stream" in content_type:
        warnings.append("Streaming (SSE) agent detected")
        return {"type": "stream"}

    try:
        return {"type": "json", "data": res.json()}
    except Exception:
        return {"type": "text", "data": res.text}


def validate_single_agent_card(agent_card: Dict[str, Any], agent_id: str = None) -> Dict[str, Any]:
    errors = []
    warnings = []
    
    agent_identifier = agent_id or agent_card.get("name", "unknown")
    
    if not agent_card.get("name"):
        errors.append(f"Agent '{agent_identifier}' missing 'name' field")
    
    if not agent_card.get("capabilities"):
        errors.append(f"Agent '{agent_identifier}' missing 'capabilities' field")
    
    if not agent_card.get("skills"):
        errors.append(f"Agent '{agent_identifier}' missing 'skills' field")
    
    capabilities = agent_card.get("capabilities", {})
    if capabilities and not isinstance(capabilities, dict):
        warnings.append(f"Agent '{agent_identifier}' capabilities should be an object")
    
    skills = agent_card.get("skills", [])
    if skills and not isinstance(skills, list):
        errors.append(f"Agent '{agent_identifier}' skills should be an array")
    
    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings
    }


async def fetch_and_validate_agent(
    client: httpx.AsyncClient,
    agent_info: Dict[str, Any],
    headers: Dict[str, str]
) -> Dict[str, Any]:
    
    agent_id = agent_info.get("agent_id")
    agent_card_url = agent_info.get("agent_card_url")
    
    if not agent_card_url:
        return {
            "agent_id": agent_id,
            "agent_name": agent_info.get("name"),
            "valid": False,
            "errors": ["Missing agent_card_url"],
            "warnings": []
        }
    
    try:
        res = await client.get(agent_card_url, headers=headers)
        
        if res.status_code == 401:
            return {
                "agent_id": agent_id,
                "agent_name": agent_info.get("name"),
                "valid": False,
                "errors": ["Unauthorized while fetching agent card"],
                "warnings": []
            }
        
        if res.status_code != 200:
            return {
                "agent_id": agent_id,
                "agent_name": agent_info.get("name"),
                "valid": False,
                "errors": [f"Agent card fetch failed: HTTP {res.status_code}"],
                "warnings": []
            }
        
        try:
            individual_card = res.json()
        except Exception as e:
            return {
                "agent_id": agent_id,
                "agent_name": agent_info.get("name"),
                "valid": False,
                "errors": [f"Agent card is not valid JSON: {str(e)}"],
                "warnings": []
            }
        
        
        validation_result = validate_single_agent_card(individual_card, agent_id)
        
        return {
            "agent_id": agent_id,
            "agent_name": individual_card.get("name") or agent_info.get("name"),
            "valid": validation_result["valid"],
            "errors": validation_result["errors"],
            "warnings": validation_result["warnings"],
            "agent_card": individual_card,
            "capabilities": individual_card.get("capabilities"),
            "skills": individual_card.get("skills")
        }
        
    except Exception as e:
        return {
            "agent_id": agent_id,
            "agent_name": agent_info.get("name"),
            "valid": False,
            "errors": [f"Exception while validating agent: {str(e)}"],
            "warnings": []
        }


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

        async with httpx.AsyncClient(timeout=timeout, verify=False) as client:
            res = await client.get(agent_card_url, headers=headers)
            if res.status_code == 401:
                raise Exception("Unauthorized while fetching agent card")

            if res.status_code != 200:
                raise Exception(f"Agent card fetch failed: {res.status_code}")

            try:
                agent_card = res.json()
            except Exception:
                raise Exception(f"Agent card is not valid JSON: {res.text}")


            is_gateway = agent_card.get("gateway") and agent_card.get("agents")
            
            if is_gateway:
                warnings.append("Gateway response detected with multiple agents")
                
                if not isinstance(agent_card.get("agents"), list):
                    raise Exception("Gateway 'agents' field must be an array")
                
                total_agents = len(agent_card.get("agents", []))
                
                agent_validations = []
                
                for agent_info in agent_card.get("agents", []):
                    validation_result = await fetch_and_validate_agent(
                        client, agent_info, headers
                    )
                    agent_validations.append(validation_result)
                
                total_valid = sum(1 for av in agent_validations if av["valid"])
                total_invalid = total_agents - total_valid
                
                all_errors = []
                all_warnings = []
                for av in agent_validations:
                    for err in av.get("errors", []):
                        all_errors.append(f"[{av['agent_id']}] {err}")
                    for warn in av.get("warnings", []):
                        all_warnings.append(f"[{av['agent_id']}] {warn}")
                
                errors.extend(all_errors)
                warnings.extend(all_warnings)
                
                all_agents_valid = total_valid == total_agents
                
                if not all_agents_valid:
                    warnings.append(f"{total_invalid} out of {total_agents} agents failed validation")
                
                return {
                    "valid_a2a": all_agents_valid,
                    "is_gateway": True,
                    "errors": errors,
                    "warnings": warnings,
                    "gateway_info": {
                        "name": agent_card.get("gateway"),
                        "description": agent_card.get("description"),
                        "version": agent_card.get("version"),
                        "total_agents": total_agents,
                        "valid_agents": total_valid,
                        "invalid_agents": total_invalid
                    },
                    "agent_validations": agent_validations,
                    "rpc_endpoint": rpc_url
                }
            
            else:
                validation_result = validate_single_agent_card(agent_card)
                
                if not validation_result["valid"]:
                    errors.extend(validation_result["errors"])
                
                warnings.extend(validation_result["warnings"])
                
                if errors:
                    raise Exception("; ".join(errors))

        rpc_headers = headers.copy()
        rpc_headers["Content-Type"] = "application/json"
        
        async with httpx.AsyncClient(timeout=timeout, verify=False) as client:

            describe_payload = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "describe_agent"
            }

            try:
                res = await client.post(rpc_url, json=describe_payload, headers=headers)

                if res.status_code == 404:
                    warnings.append("RPC path failed, trying base URL")
                    res = await client.post(fallback_rpc_url, json=describe_payload, headers=rpc_headers)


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


            except Exception as e:
                raise Exception(f"describe_agent failed: {str(e)}")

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
            "is_gateway": False,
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
