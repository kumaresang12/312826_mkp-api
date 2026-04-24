import logging
import traceback
from uuid import uuid4
from typing import Dict, Any, List, Optional

import httpx
import json

from a2a.client import A2ACardResolver
from a2a.client.client import ClientConfig
from a2a.client.client_factory import ClientFactory
from a2a.utils.constants import AGENT_CARD_WELL_KNOWN_PATH
from a2a.types import MessageSendParams, SendStreamingMessageRequest,SendMessageRequest

from services.mcpValidatorService import build_mcp_auth_headers
from services.agentAuthenticationServicegraphql import get_auth_by_agent_name


async def build_headers_from_db(agent_name: str, db_pool) -> Dict[str, str]:
    try:
        
        if not agent_name:
            return {}

        auth_record = await get_auth_by_agent_name(db_pool, agent_name)
        print("Auth record in a2a: ", auth_record)
        if not auth_record:
            return {}

        db_auth_type = auth_record.get("auth_type", "").lower()
        headers = await build_mcp_auth_headers(db_auth_type, auth_record)
        print("headers in a2a:",headers)
        return headers
        
    except Exception as e:
        traceback.print_exc()
        return {}


def safe_pb_to_dict(agent_card) -> Dict[str, Any]:
    try:
        result = {
            "name": getattr(agent_card, "name", ""),
            "description": getattr(agent_card, "description", ""),
            "url": getattr(agent_card, "url", ""),
            "version": getattr(agent_card, "version", ""),
        }
        
        skills = []
        try:
            skills_pb = getattr(agent_card, "skills", [])
            for skill in skills_pb:
                skill_dict = {
                    "id": getattr(skill, "id", ""),
                    "name": getattr(skill, "name", ""),
                    "description": getattr(skill, "description", ""),
                }
                if hasattr(skill, "tags"):
                    skill_dict["tags"] = list(getattr(skill, "tags", []))
                if hasattr(skill, "examples"):
                    skill_dict["examples"] = list(getattr(skill, "examples", []))
                if hasattr(skill, "inputModes"):
                    skill_dict["inputModes"] = list(getattr(skill, "inputModes", []))
                if hasattr(skill, "outputModes"):
                    skill_dict["outputModes"] = list(getattr(skill, "outputModes", []))
                skills.append(skill_dict)
        except Exception as e:
            print(f"[DEBUG]  Skills extraction failed: {e}")
        
        result["skills"] = skills
        
        capabilities = {}
        try:
            caps = getattr(agent_card, "capabilities", None)
            if caps:
                capabilities = {
                    "streaming": getattr(caps, "streaming", False),
                    "pushNotifications": getattr(caps, "pushNotifications", False),
                    "stateTransitionHistory": getattr(caps, "stateTransitionHistory", False),
                }
        except Exception as e:
            print(f"[DEBUG]  Capabilities extraction failed: {e}")
        
        result["capabilities"] = capabilities
        
        try:
            auth = getattr(agent_card, "authentication", None)
            if auth:
                result["authentication"] = {
                    "schemes": list(getattr(auth, "schemes", []))
                }
        except Exception as e:
            print(f"[DEBUG]  Authentication extraction failed: {e}")
        
        try:
            result["defaultInputModes"] = list(getattr(agent_card, "defaultInputModes", []))
            result["defaultOutputModes"] = list(getattr(agent_card, "defaultOutputModes", []))
        except Exception as e:
            print(f"[DEBUG]  Input/Output modes extraction failed: {e}")
        
        
        return result
        
    except Exception as e:
        traceback.print_exc()
        return {
            "name": "",
            "skills": [],
            "capabilities": {}
        }

def validate_agent_card_dict(card: Dict[str, Any], agent_id: str = None):
    errors = []
    warnings = []

    name = card.get("name") or agent_id or "unknown"

    if not card.get("name"):
        errors.append(f" Missing name: {name}")
    if not card.get("capabilities"):
        warnings.append(f" Missing capabilities: {name}")
    if not card.get("skills"):
        errors.append(f" Missing skills: {name}")
    skills = card.get("skills") or []

    for skill in skills:
        skill_id = skill.get("id") or "unknown_skill"

        input_schema = (
            skill.get("inputSchema")
            or skill.get("input_schema")
            or skill.get("input_output", {}).get("input")
            )
        if not input_schema:
            warnings.append(f"Skill '{skill_id}' missing inputSchema")

        output_schema = (
            skill.get("outputSchema")
            or skill.get("output_schema")
            or skill.get("input_output", {}).get("output")
        )

        if not output_schema:
            warnings.append(f"Skill '{skill_id}' missing outputSchema")

    return {"valid": len(errors) == 0, "errors": errors, "warnings": warnings}


async def create_a2a_client(
    base_url: str, 
    headers: Dict[str, str],
    agent_card_path: Optional[str] = None
):
    
    if agent_card_path:
        print(f"[DEBUG] Using custom agent card path: {agent_card_path}")
    
    httpx_client = None
    
    try:
        httpx_client = httpx.AsyncClient(headers=headers, timeout=30.0, verify=False)
        
        if agent_card_path:
            resolver = A2ACardResolver(
                httpx_client=httpx_client,
                base_url=base_url.rstrip("/"),
                agent_card_path=agent_card_path
            )
        else:
            resolver = A2ACardResolver(
                httpx_client=httpx_client,
                base_url=base_url.rstrip("/")
            )
        
        agent_card = await resolver.get_agent_card()

        from a2a.client import A2AClient
        client = A2AClient(httpx_client=httpx_client, agent_card=agent_card)

        return client, httpx_client, agent_card

    except Exception as e:
        if httpx_client:
            try:
                await httpx_client.aclose()
            except Exception:
                pass
        
        traceback.print_exc()
        raise Exception(f"A2A client init failed: {str(e)}")


async def validate_single_agent(
    base_url: str,
    headers: Dict[str, str],
    manifest: Dict[str, Any],
    agent_card_path: Optional[str] = None
):

    errors = []
    warnings = []
    compliance = []

    client = None
    httpx_client = None
    card_dict = {}
    chat_response = None
    chat_status = None

    try:
        client, httpx_client, agent_card = await create_a2a_client(
            base_url,
            headers,
            agent_card_path
        )

        card_dict = safe_pb_to_dict(agent_card)

    except Exception as e:
        errors.append(f"Failed to create A2A client: {str(e)}")
        return {
            "valid": False,
            "valid_a2a": False,
            "is_gateway": False,
            "errors": errors,
            "warnings": [],
            "compliance_issues": [],
            "chat_status": None,
            "chat_response": None,
            "skill_id": None,
            "agent_card": {},
            "capabilities": {},
            "rpc_endpoint": base_url
        }

    try:
        try:
            v = validate_agent_card_dict(card_dict)
            errors.extend(v["errors"])
            warnings.extend(v["warnings"])
        except Exception as e:
            errors.append(f"Card validation failed: {str(e)}")

        skill_id = None
        skills = card_dict.get("skills", [])
        if skills:
            skill_id = skills[0].get("id")

        try:
            input_output = manifest.get("input_output", {})
            chat_test = (
                input_output
                .get("input", {})
                .get("input_prompt", {})
                .get("chat_test", {})
            )

            request_body = chat_test.get("request_body", {})

            if not request_body:
                raise Exception("Missing request_body in input_prompt.chat_test")


        except Exception as e:
            errors.append(f"Failed to extract input prompt: {str(e)}")
            request_body = {}

        agent_url = card_dict.get("url") or base_url
        if agent_card_path and agent_card_path in agent_url:
            rpc_endpoint = agent_url.replace(agent_card_path, "")
        else:
            try:
                rpc_path = manifest.get("deployment", {}).get("agentAsA2A", {}).get("server", {}).get("rpc_path")
                if rpc_path:
                    rpc_endpoint = f"{base_url.rstrip('/')}{rpc_path}"
                else:
                    rpc_endpoint = agent_url
            except:
                rpc_endpoint = agent_url
        

        try:
    
            async with httpx.AsyncClient(
                timeout=10.0,
                verify=False,   
                headers=headers
            ) as test_client:

                health_check_payload = {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "describe_agent",
                    "params": {}
                }

                res = await test_client.post(
                    rpc_endpoint, 
                    json=health_check_payload
                )

                chat_status = res.status_code
        

                if res.status_code == 200:
            
                    try:
                        response_data = res.json()
                        if "result" in response_data:
                            print("[DEBUG] Valid JSON-RPC response with result")
                        elif "error" in response_data:
                            error_code = response_data["error"].get("code")
                            if error_code == -32601:
                                print("[DEBUG]  Endpoint responding (method not found is expected)")
                            else:
                                warnings.append(f"JSON-RPC error: {response_data['error']}")
                    except Exception as e:
                        warnings.append(f"Could not parse JSON-RPC response: {str(e)}")
                
                elif res.status_code == 404:
                    errors.append(f" Agent endpoint not found: {rpc_endpoint}")
                elif res.status_code == 401 or res.status_code == 403:
                    errors.append(f" Authentication failed: {res.status_code}")
                else:
                    warnings.append(f"Non-200 response: {res.status_code}")

        except Exception as e:
            errors.append(f" Agent not reachable: {str(e)}")
            chat_status = 500
            traceback.print_exc()

        try:

            payload = {
                "message": {
                    "role": "user",
                    "parts": [
                        {
                            "kind": "data",
                            "data": request_body or {"text": "Hello world"}  # ✅ Fallback
                        }
                    ],
                    "message_id": uuid4().hex
                }
            }
    
            if skill_id:
                payload["skill"] = skill_id

            capabilities = card_dict.get("capabilities", {})
            supports_streaming = capabilities.get("streaming", False)
    
    
            if supports_streaming:
        
                streaming_request = SendStreamingMessageRequest(
                    id=str(uuid4()),
                    params=MessageSendParams(**payload)
                )
        
                response_chunks = []
                chunk_count = 0
                async for chunk in client.send_message_streaming(streaming_request):
                    chunk_dict = chunk.model_dump(mode="json", exclude_none=True)
                    response_chunks.append(chunk_dict)
                    chunk_count += 1
        
                chat_response = response_chunks
                chat_status = 200
        
            else:
        
                request = SendMessageRequest(
                    id=str(uuid4()),
                    params=MessageSendParams(**payload)
                )

                response = await client.send_message(request)
                chat_response = response.model_dump(mode="json", exclude_none=True)
                chat_status = 200

        except Exception as e:
            error_msg = str(e)
            warnings.append(f" SDK execution skipped: {error_msg}")
            chat_response = None
            print(f"[DEBUG] ⚠️SDK execution failed (non-fatal): {error_msg}")

        is_valid = (
            len(errors) == 0
            and chat_status == 200
        )

        if chat_response is None:
            warnings.append("A2A SDK returned no response (non-fatal)")

        return {
            "valid": is_valid,
            "valid_a2a": is_valid,
            "is_gateway": False,
            "errors": errors,
            "warnings": warnings,
            "compliance_issues": compliance,
            "chat_status": chat_status,
            "chat_response": chat_response,
            "skill_id": skill_id,
            "agent_card": card_dict,
            "capabilities": card_dict.get("capabilities", {}),
            "rpc_endpoint": rpc_endpoint
        }

    except Exception as e:
        print(f"[DEBUG] Unexpected error: {e}")
        traceback.print_exc()

        return {
            "valid": False,
            "valid_a2a": False,
            "is_gateway": False,
            "errors": [f"Unexpected error: {str(e)}"],
            "warnings": warnings,
            "compliance_issues": compliance,
            "chat_status": 500,
            "chat_response": str(e),
            "skill_id": None,
            "agent_card": card_dict,
            "capabilities": {},
            "rpc_endpoint": base_url
        }

    finally:
        if client:
            try:
                await client.close()
            except Exception as e:
                print(f"[DEBUG] Error closing A2A client: {e}")

        if httpx_client:
            try:
                await httpx_client.aclose()
            except Exception as e:
                print(f"[DEBUG] Error closing HTTP client: {e}")

async def validate_gateway(
    agent_card: Dict[str, Any],
    base_url: str,
    headers: Dict[str, str],
    manifest: Dict[str, Any],
    agent_card_path: Optional[str] = None
):
    results = []
    all_errors = []
    all_warnings = []

    try:
        agents = agent_card.get("agents", [])

        for i, agent_info in enumerate(agents):
            agent_url = agent_info.get("url")
            agent_id = agent_info.get("id") or agent_info.get("name") or f"agent_{i}"
            

            if not agent_url:
                error_msg = f" {agent_id} missing url"
                all_errors.append(error_msg)
                results.append({
                    "valid": False,
                    "errors": [error_msg],
                    "warnings": [],
                    "agent_id": agent_id
                })
                continue

            try:
                child_base = agent_url
                child_path = None
                
                for suffix in ["/.well-known/agent-card", "/agent-card"]:
                    if suffix in child_base:
                        child_path = suffix
                        child_base = child_base.replace(suffix, "")
                        break
                

                # Validate child agent
                result = await validate_single_agent(
                    child_base, 
                    headers, 
                    manifest,
                    child_path
                )

                result["agent_id"] = agent_id
                result["agent_url"] = agent_url
                results.append(result)

                all_errors.extend(result.get("errors", []))
                all_warnings.extend(result.get("warnings", []))

            except Exception as e:
                error_msg = f" {agent_id} failed: {str(e)}"
                all_errors.append(error_msg)
                results.append({
                    "valid": False,
                    "errors": [error_msg],
                    "warnings": [],
                    "agent_id": agent_id,
                    "agent_url": agent_url if 'agent_url' in locals() else None
                })
                traceback.print_exc()

        valid_count = sum(1 for r in results if r.get("valid", False))
        

        return {
            "valid_a2a": valid_count == len(results) and len(results) > 0,
            "is_gateway": True,
            "agent_validations": results,
            "errors": all_errors,
            "warnings": all_warnings,
            "gateway_info": {
                "total_agents": len(results),
                "valid_agents": valid_count,
                "invalid_agents": len(results) - valid_count
            }
        }

    except Exception as e:
        traceback.print_exc()
        
        return {
            "valid_a2a": False,
            "is_gateway": True,
            "agent_validations": results,
            "errors": all_errors + [f" Gateway validation failed: {str(e)}"],
            "warnings": all_warnings,
            "gateway_info": {
                "total_agents": len(results),
                "valid_agents": 0,
                "invalid_agents": len(results)
            }
        }


async def validate_a2a_async(
    a2a_config: Dict[str, Any],
    runtime_context: Dict[str, Any],
    db_pool
):
    print("\n===== DEBUG: validate_a2a_async =====")
    print(f"[DEBUG] runtime_context received: {runtime_context}") 
    base_url = None
    agent_name = None
    
    try:
        try:
            base_url = runtime_context["base_url"]
            agent_name = runtime_context["agent_name"]
        except KeyError as e:
            raise Exception(f"Missing required runtime_context field: {str(e)}")


        headers = await build_headers_from_db(agent_name, db_pool)

        try:
            path = a2a_config["deployment"]["agentAsA2A"]["server"].get(
                "agent_card_path",
                AGENT_CARD_WELL_KNOWN_PATH
            )
        except (KeyError, TypeError) as e:
            raise Exception(f"Invalid a2a_config structure: {str(e)}")

        agent_card_url = f"{base_url.rstrip('/')}{path}"

        agent_card = None
        try:
            async with httpx.AsyncClient(timeout=30.0, verify=False, headers=headers) as client:
                res = await client.get(agent_card_url)
                
                if res.status_code != 200:
                    raise Exception(f"Agent card fetch failed: HTTP {res.status_code}")
                
                agent_card = res.json()
                
        except Exception as e:
            raise Exception(f"Failed to fetch agent card from {agent_card_url}: {str(e)}")

        is_gateway = agent_card.get("gateway") and agent_card.get("agents")
        
        a2a_config_with_input = {
            **a2a_config,
            "input_output": runtime_context.get("input_output", {})
        }
        if is_gateway:
            result = await validate_gateway(
                agent_card, 
                base_url, 
                headers, 
                a2a_config_with_input,
                path
            )
        else:
            result = await validate_single_agent(
                base_url, 
                headers, 
                a2a_config_with_input,
                path
            )

        return result

    except Exception as e:
        traceback.print_exc()
        
        context = f"Agent: {agent_name}, URL: {base_url}" if agent_name and base_url else "Unknown"
        raise Exception(f"A2A validation failed ({context}): {str(e)}")
