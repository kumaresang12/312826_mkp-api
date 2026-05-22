import logging
import traceback
from uuid import uuid4
from typing import Dict, Any, List, Optional

import httpx
import json

from a2a.client import A2ACardResolver,A2AClient
from a2a.client.client import ClientConfig
from a2a.client.client_factory import ClientFactory
from a2a.utils.constants import AGENT_CARD_WELL_KNOWN_PATH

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
            "protocolVersion": getattr(agent_card, "protocolVersion", ""),
            "preferredTransport": getattr(agent_card, "preferredTransport", ""),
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
                    skill_dict["tags"] = list(getattr(skill, "tags", [])  or [] )
                if hasattr(skill, "examples"):
                    skill_dict["examples"] = list(getattr(skill, "examples", [])  or [])
                if hasattr(skill, "inputModes"):
                    skill_dict["inputModes"] = list(getattr(skill, "inputModes", [])  or [])
                if hasattr(skill, "outputModes"):
                    skill_dict["outputModes"] = list(getattr(skill, "outputModes", [])  or [])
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
            result["defaultInputModes"] = list(getattr(agent_card, "defaultInputModes", [])  or [])
            result["defaultOutputModes"] = list(getattr(agent_card, "defaultOutputModes", [])  or [])
        except Exception as e:
            print(f"[DEBUG]  Input/Output modes extraction failed: {e}")
        
        try:
            security_schemes = getattr(agent_card,"securitySchemes", None)
            if security_schemes:
                result["securitySchemes"] = dict(security_schemes)
            else:
                result["securitySchemes"] = {}
        except Exception as e:
            print(f"[DEBUG] Security schemes extraction failed: {e}")
        
        return result
        
    except Exception as e:
        traceback.print_exc()
        return {
            "name": "",
            "skills": [],
            "capabilities": {}
        }

def validate_agent_card_dict(card: Dict[str, Any], agent_id: str = None):
    print("[DEBUG] Starting agent card validation")
    errors = []
    warnings = []

    name = card.get("name") or agent_id or "unknown"

    # --------------------------------------------------
    # REQUIRED ROOT FIELDS
    # --------------------------------------------------

    required_fields = [
        "name",
        "description",
        "url",
        "version",
        "skills",
        "capabilities",
    ]

    for field in required_fields:
        
        value = card.get(field)
        print(
           f"[DEBUG REQUIRED FIELD] {field} = "
            f"{type(value)} :: {value}"
        )
        if value is None:
            errors.append(f"Missing required field: {field}")

        elif isinstance(value, str) and not value.strip():
            errors.append(f"Empty required field: {field}")

        elif isinstance(value, list) and len(value) == 0:
            errors.append(f"Empty required field: {field}")

        elif isinstance(value, dict) and len(value) == 0:
            errors.append(f"Empty required field: {field}")


    # --------------------------------------------------
    # VALIDATE DEFAULT INPUT/OUTPUT MODES
    # --------------------------------------------------

    allowed_modes = [
        "text/plain",
        "application/json",
    ]

    default_input_modes = card.get("defaultInputModes", [])

    if default_input_modes:

        if not isinstance(default_input_modes, list):
            errors.append("defaultInputModes must be array")

        else:
            for mode in default_input_modes:

                if mode not in allowed_modes:
                    errors.append(
                        f"Invalid defaultInputMode: {mode}"
                    )

    default_output_modes = card.get("defaultOutputModes", [])

    if default_output_modes:

        if not isinstance(default_output_modes, list):
            errors.append("defaultOutputModes must be array")

        else:
            for mode in default_output_modes:

                if mode not in allowed_modes:
                    errors.append(
                        f"Invalid defaultOutputMode: {mode}"
                    )

    # --------------------------------------------------
    # VALIDATE CAPABILITIES
    # --------------------------------------------------

    capabilities = card.get("capabilities", {})

    if capabilities:

        required_capabilities = [
            "streaming",
            "pushNotifications",
        ]

        for cap in required_capabilities:

            if cap not in capabilities:
                errors.append(
                    f"Missing capability field: {cap}"
                )

            elif not isinstance(capabilities.get(cap), bool):
                errors.append(
                    f"Capability '{cap}' must be boolean"
                )

    # --------------------------------------------------
    # VALIDATE SECURITY SCHEMES
    # --------------------------------------------------

    security_schemes = card.get("securitySchemes")

    if security_schemes is not None:
        print("[DEBUG SECURITY SCHEMES]")
        print(type(security_schemes))
        print(security_schemes)
        if not isinstance(security_schemes, dict):
            errors.append("securitySchemes must be object")

        else:

            for scheme_name, scheme in security_schemes.items():

                if not isinstance(scheme, dict):
                    errors.append(
                        f"Invalid security scheme: {scheme_name}"
                    )
                    continue

                scheme_type = scheme.get("type")

                if scheme_type not in ["http", "apiKey", "oauth2"]:
                    errors.append(
                        f"Invalid security scheme type "
                        f"for {scheme_name}: {scheme_type}"
                    )

    # --------------------------------------------------
    # VALIDATE SKILLS
    # --------------------------------------------------

    skills = card.get("skills") or []

    if not isinstance(skills, list):
        errors.append("skills must be array")
        skills = []

    for skill in skills:

        skill_id = skill.get("id") or "unknown_skill"

        # ----------------------------------------------
        # REQUIRED SKILL FIELDS
        # ----------------------------------------------

        required_skill_fields = [
            "id",
            "name",
            "description",
        ]

        for field in required_skill_fields:

            value = skill.get(field)

            if value is None:
                errors.append(
                    f"Skill '{skill_id}' missing field: {field}"
                )

            elif isinstance(value, str) and not value.strip():
                errors.append(
                    f"Skill '{skill_id}' has empty field: {field}"
                )

        # ----------------------------------------------
        # INPUT MODES
        # ----------------------------------------------

        input_modes = skill.get("inputModes", [])

        if input_modes:

            if not isinstance(input_modes, list):
                errors.append(
                    f"Skill '{skill_id}' inputModes must be array"
                )

            else:

                for mode in input_modes:

                    if mode not in allowed_modes:
                        errors.append(
                            f"Skill '{skill_id}' invalid inputMode: {mode}"
                        )

        # ----------------------------------------------
        # OUTPUT MODES
        # ----------------------------------------------

        output_modes = skill.get("outputModes", [])

        if output_modes:

            if not isinstance(output_modes, list):
                errors.append(
                    f"Skill '{skill_id}' outputModes must be array"
                )

            else:

                for mode in output_modes:

                    if mode not in allowed_modes:
                        errors.append(
                            f"Skill '{skill_id}' invalid outputMode: {mode}"
                        )

    print("[DEBUG VALIDATION ERRORS]", errors)
    print("[DEBUG VALIDATION WARNINGS]", warnings)
    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings
    }

async def create_a2a_client(
base_url: str,
headers: Dict[str, str],
agent_card_path: Optional[str] = None
):

    if agent_card_path:
        print(f"[DEBUG] Using custom agent card path: {agent_card_path}")

    httpx_client = None

    try:

        httpx_client = httpx.AsyncClient(
            headers=headers,
            timeout=httpx.Timeout(
                connect=10.0,
                read=120.0,
                write=30.0,
                pool=10.0
            ),
            follow_redirects=True,
            verify=False
        )

        print(
            "[DEBUG A2A] httpx client headers =",
            httpx_client.headers
        )
        print("[DEBUG AUTH HEADERS]", headers)
        resolver = A2ACardResolver(
            httpx_client=httpx_client,
            base_url=base_url.rstrip("/"),
            agent_card_path=agent_card_path or AGENT_CARD_WELL_KNOWN_PATH
        )

        print("[DEBUG A2A] fetching agent card...")

        agent_card = await resolver.get_agent_card()

        print("[DEBUG A2A] agent card fetched successfully")

        client = A2AClient(
                agent_card=agent_card,
                httpx_client=httpx_client,
        )


        print(
            "[DEBUG A2A] SDK client created =",
            type(client)
        )
        
        transport = getattr(client, "_transport", None)

        if transport:
            print( "[DEBUG A2A] replacing SDK transport httpx client" ) 
            setattr( transport, "_httpx_client", httpx_client )
            print( "[DEBUG A2A] transport replacement completed" )
            replaced_client = getattr( transport, "_httpx_client", None )
            print( "[DEBUG A2A] transport headers after replacement =", replaced_client.headers if replaced_client else None )

        return client, httpx_client, agent_card

    except Exception as e:

        if httpx_client:
            try:
                await httpx_client.aclose()
            except Exception:
                pass

        traceback.print_exc()

        raise Exception(
            f"A2A client init failed: {str(e)}"
        )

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
        print("[DEBUG PARSED AGENT CARD]")
        print(json.dumps(card_dict, indent=2, default=str))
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

        card_validation = validate_agent_card_dict(card_dict)

        errors.extend(card_validation.get("errors", []))
        warnings.extend(card_validation.get("warnings", []))
        
        capabilities = card_dict.get("capabilities", {})
        skills = card_dict.get("skills") or []
        skill_id = None

        if skills:
            skill_id = skills[0].get("id")


        agent_url = card_dict.get("url") or base_url
        rpc_endpoint = agent_url

        if agent_card_path and agent_card_path in rpc_endpoint:
            rpc_endpoint = rpc_endpoint.replace(agent_card_path, "")



        is_valid = (
            len(errors) == 0
        )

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
            "capabilities": capabilities,
            "rpc_endpoint": rpc_endpoint
        }

    except Exception as e:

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

        client = None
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
    base_url = None
    agent_name = None
    
    try:
        try:
            base_url = runtime_context["full_url"]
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
