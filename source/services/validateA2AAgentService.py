import json
import uuid
import re
from typing import Any, Dict, Optional

import httpx
from a2a.types import AgentCard
from a2a.client.client import ClientConfig
from a2a.client.client_factory import ClientFactory
from a2a.types import DataPart, Message, TextPart
from connector.database.postgresConnector import get_db_pool
from services.agentAuthenticationServicegraphql import get_auth_by_agent_name
from services.appConfigServicegraphql import get_config_by_type_and_name
from services.encryption.encryptionData import decrypt_key
from services.mcpOnlyValidatorService import fetch_oauth_token
from langchain_openai import AzureChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage
from litellm import acompletion

VALID_TASK_STATES = {
    "submitted",
    "working",
    "completed",
    "input-required",
    "failed",
    "TASK_STATE_SUBMITTED",
    "TASK_STATE_WORKING",
    "TASK_STATE_COMPLETED",
    "TASK_STATE_INPUT_REQUIRED",
    "TASK_STATE_FAILED",
}

AGENT_CARD_REQUIRED_FIELDS = [
    "name",
    "description",
    "version",
    "skills",
    "capabilities",
]

AGENT_SKILL_REQUIRED_FIELDS = [
    "id",
    "name",
    "description",
]


def get_value(obj: Dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in obj:
            return obj[key]
    return None


def join_url(base_url: str, path: str) -> str:
    return base_url.rstrip("/") + "/" + path.lstrip("/")


def to_full_url(base_url: str, path: str) -> str:
    if not path:
        return base_url
    path_str = str(path).strip()
    if path_str.lower().startswith("http://") or path_str.lower().startswith("https://"):
        return path_str
    return join_url(base_url, path_str)


def normalize_url(url: Optional[str]) -> Optional[str]:
    if url is None:
        return None
    return str(url).strip().rstrip("/")


def response_obj(
    status_code: int,
    status_message: str,
    data: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    return {
        "status_code": status_code,
        "status_message": status_message,
        "data": build_a2a_agent_response_data(status_code, status_message, data),
    }


def build_a2a_agent_response_data(
    status_code: int,
    status_message: str,
    data: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    data = data.copy() if isinstance(data, dict) else {}

    llm_analysis = data.get("llm_analysis")
    agent_name = data.get("agentName") or data.get("agent_name")
    warnings = data.get("warnings")
    if warnings is None:
        warnings = []

    endpoint_warning = data.get("endpoint_warning")
    if isinstance(endpoint_warning, dict):
        endpoint_warning_text = endpoint_warning.get("warning")
        if endpoint_warning_text and endpoint_warning_text not in warnings:
            warnings.append(endpoint_warning_text)

    suggestions = data.get("suggestions")
    if suggestions is None:
        suggestions = []
        if llm_analysis:
            suggestions.append(llm_analysis)

    raw_agent_response = data.get("rawAgentResponse", data.get("raw_agent_response"))
    if (raw_agent_response is None or raw_agent_response == {}) and data.get("fallback_result") is not None:
        raw_agent_response = data.get("fallback_result")

    base_data = {
        "validManifest": data.get("validManifest", status_code == 200),
        "validA2Aagent": data.get("validA2Aagent", status_code == 200),
        "errors": data.get("errors") if data.get("errors") is not None else (
            [status_message] if status_code != 200 else None
        ),
        "warnings": warnings,
        "suggestions": suggestions,
        "agentName": agent_name,
        "agentMode": data.get("agentMode", data.get("agent_mode", "a2aagent")),
        "streaming": data.get("streaming", False),
        "inputMode": data.get("inputMode", data.get("input_mode")),
        "responseKind": data.get("responseKind", data.get("response_kind")),
        "taskState": data.get("taskState", data.get("task_state")),
        "agentResponseSummary": data.get("agentResponseSummary", data.get("agent_response_summary")),
        "rawAgentResponse": raw_agent_response,
        "manifestHealthResult": data.get("manifestHealthResult", data.get("manifest_health_result")),
    }

    # Preserve existing data fields, while ensuring the requested static fields are always present.
    merged = {**base_data, **data}
    return merged


def scrub_sensitive_data(obj: Any, depth: int = 0, max_depth: int = 10) -> Any:
    """
    Recursively scrub sensitive data from an object (dict, list, or string).
    Removes/masks Authorization headers, API keys, tokens, secrets, etc.
    """
    if depth > max_depth:
        return obj

    if isinstance(obj, dict):
        scrubbed = {}
        for key, value in obj.items():
            key_lower = key.lower()
            # Check if this key looks like sensitive data
            if any(
                sensitive in key_lower
                for sensitive in [
                    "authorization",
                    "api_key",
                    "api-key",
                    "apikey",
                    "token",
                    "secret",
                    "password",
                    "passwd",
                    "bearer",
                    "x-api-key",
                    "access_token",
                    "refresh_token",
                    "client_secret",
                    "private_key",
                ]
            ):
                scrubbed[key] = "***REDACTED***"
            else:
                scrubbed[key] = scrub_sensitive_data(value, depth + 1, max_depth)
        return scrubbed
    elif isinstance(obj, list):
        return [scrub_sensitive_data(item, depth + 1, max_depth) for item in obj]
    elif isinstance(obj, str):
        # Mask email addresses, IP addresses, and potential tokens/keys
        # Redact email addresses
        obj = re.sub(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", "***EMAIL_REDACTED***", obj)
        # Redact potential tokens (long base64-like strings)
        obj = re.sub(r"(bearer\s+|Bearer\s+)[a-zA-Z0-9\-_.~+/]+=*", "Bearer ***TOKEN_REDACTED***", obj, flags=re.IGNORECASE)
        return obj
    else:
        return obj


async def fetch_llm_config():
    """Fetch LLM configuration from application config store. Returns None if config not found or DB error occurs."""
    try:
        db_pool = await get_db_pool()
        if isinstance(db_pool, Exception):
            return None

        llm_config = await get_config_by_type_and_name(db_pool, "LLM", "LITELLM")

        if not llm_config:
            return None

        return llm_config

    except Exception as exc:
        # Log the error but don't fail - execution continues without LLM analysis
        return None


async def get_llm_analysis_for_failed_response(
    response: Dict[str, Any],
    failure_context: str,
) -> Optional[str]:
    """
    Get LLM analysis of why the validation failed with context-aware remediation steps.
    Scrubs sensitive data before sending to LLM.
    
    failure_context: Description of what validation failed (e.g., "agent_card_unreachable", 
                     "missing_request_body", "invalid_task_state", etc.)
    """
    try:
        # Scrub the response before sending to LLM
        scrubbed_response = scrub_sensitive_data(response)

        # Build context-aware remediation guidance
        remediation_guidance = {
            "agent_card_unreachable": "The agent card endpoint is not reachable. Please validate the agent card URL is correct and the agent service is running. If the endpoint requires authentication, confirm that the configured auth credentials are valid.",
            "missing_required_fields": "Required fields are missing from the agent card. Please check the agent card includes all mandatory fields: name, description, version, skills, capabilities, defaultInputModes, defaultOutputModes, and a valid execution URL.",
            "invalid_agent_card": "The agent card failed validation against the A2A SDK. Please review the agent card structure and ensure it complies with A2A protocol specifications.",
            "missing_request_body": "The manifest file is missing a request body in the fallback configuration. Please provide a valid JSON-RPC request body in the manifest's input_output.input.input_prompt.json_rpc_send_message.request_body field.",
            "invalid_fallback_response": "The agent response does not conform to JSON-RPC 2.0 format or is missing required fields (jsonrpc, id, result). Please verify the agent is returning valid JSON-RPC responses.",
            "invalid_task_state": "The agent returned a task state that is not recognized by the A2A protocol. Valid states are: submitted, working, completed, input-required, failed (or their TASK_STATE_ prefixed variants). Please verify the agent is implementing the A2A protocol correctly.",
            "url_mismatch": "The agent execution URL from the agent card does not match the invocation URL from the manifest. Please ensure both point to the same endpoint.",
            "health_check_failed": "Agent health checks (readiness/liveness) failed. Please verify the agent endpoints are correctly configured in the manifest and are responding with expected status codes.",
            "missing_manifest_file": "The manifest file is missing from validation input. Please provide the manifest via manifestFile or in the request payload.",
            "invalid_manifest_json": "The manifest file is invalid JSON. Please correct the JSON syntax in the manifest.",
            "manifest_not_object": "The manifest file must be a JSON object. Please provide the manifest as a JSON object, not an array or primitive.",
            "a2a_not_enabled": "A2A validation is disabled in the input JSON. Please set deployment.agentAsA2A.enabled to true.",
            "missing_server_base_url": "The A2A server base_url is missing. Please configure deployment.agentAsA2A.server.base_url.",
            "invalid_manifest_invocation_url": "The manifest invocation endpoint is missing or invalid. Please verify deployment.service_endpoint.base_url and invocation_endpoint.route.",
            "missing_agent_name": "Missing agentName required for authentication lookup. Please provide agentName in validation input.",
            "db_connection_error": "The service could not connect to the database to fetch agent auth. Please verify DB connectivity and credentials.",
            "auth_record_not_found": "No auth configuration was found for this agent. Please verify the agentName and auth configuration in the database.",
            "unsupported_auth_type": "The auth type configured for this agent is unsupported. Please use a supported auth_type such as jwt, bearer, api_key, oauth, or oauth2.",
            "oauth_token_fetch_failed": "Failed to fetch an OAuth token for the agent auth record. Please verify OAuth client credentials and token endpoint configuration.",
            "missing_user_token": "A user token is required because this agent's auth is configured with token_type 'user-token', but no token was provided in the request. Please provide the user token.",
            "unsupported_token_type": "The token_type configured for this agent auth record is not supported. Valid values are 'user-token' and 'service-account-token'. Please update the agent auth record with a supported token_type.",
            "missing_agent_execution_url": "The agent card does not contain an execution URL. Please ensure the agent card includes a valid execution URL for the agent.",
            "fallback_not_configured": "The manifest does not configure a fallback JSON-RPC request body. Please add input_output.input.input_prompt.json_rpc_send_message.request_body to the manifest.",
            "missing_input_parameters": "Required input parameters are missing or invalid in the manifest/request body. Please define input_output.input.input_parameters.required with valid parameter names and ensure each required parameter is present in the manifest file.",
            "sdk_send_failed": "The A2A SDK failed while sending the validation message. Please verify the agent endpoint, network connectivity, and agent card configuration.",
            "unexpected_error": "An unexpected internal error occurred during validation. Please review the error details and check the validation flow.",
        }

        remediation = remediation_guidance.get(failure_context, "Please review the agent implementation and validation errors above.")

        prompt = f"""
You are an expert at helping users fix A2A (Agent-to-Agent) protocol validation failures.

A validation check failed: {failure_context}

Here is the response/data that was returned (sensitive data redacted):
{json.dumps(scrubbed_response, indent=2)}

Remediation guidance for this type of failure:
{remediation}

Based on the failure type and response data above, provide a concise, actionable message (2-3 sentences) that:
1. Clearly states what the user needs to fix
2. Explains WHY it's causing the validation to fail
3. Gives specific next steps to resolve it

Be direct and technical but focus on practical fixes the user can implement.
"""

        # Fetch LLM config from app config store
        llm_config = await fetch_llm_config()
        if not llm_config:
            return None

        config_data = llm_config.get("config_data") or {}
        secret_data = llm_config.get("secret_data") or {}

        api_key = secret_data.get("token")
        endpoint = config_data.get("endpoint")
        model = config_data.get("model")

        response = await acompletion(
            model=model,
            api_base=endpoint,
            api_key=api_key,
            temperature=0,
            messages=[
                {   
                    "role": "system",
                    "content": (
                        "You are an expert A2A protocol troubleshooter "
                        "helping users fix agent validation errors."
                    ),
                },
                {   
                    "role": "user",
                    "content": prompt,
                },
            ],
        )

        return response.choices[0].message.content

    except Exception:
        # If LLM analysis fails, log but don't fail the entire validation
        return None


def build_auth_headers(
    auth: Optional[Dict[str, Any]],
    token: Optional[str],
) -> Dict[str, str]:
    headers: Dict[str, str] = {}
    if not auth:
        return headers

    auth_type = auth.get("type", "oauth2")

    if auth_type == "oauth2" and token:
        headers["Authorization"] = f"Bearer {token}"
    elif auth_type == "bearer_token":
        bearer_token = auth.get("token") or auth.get("access_token")
        if bearer_token:
            headers["Authorization"] = f"Bearer {bearer_token}"
    elif auth_type == "jwt":
        jwt_token = auth.get("token") or auth.get("jwt")
        if jwt_token:
            headers["Authorization"] = f"Bearer {jwt_token}"
    elif auth_type == "api_key":
        api_key = auth.get("api_key")
        header_name = auth.get("header_name", "x-api-key")
        if api_key:
            headers[header_name] = api_key

    return headers


def build_manifest_url_from_manifest(manifest: Dict[str, Any]) -> Optional[str]:
    deployment = manifest.get("deployment") or {}
    service_endpoint = deployment.get("service_endpoint") or {}
    invocation_endpoint = deployment.get("invocation_endpoint") or {}

    base_url = service_endpoint.get("base_url")
    route = invocation_endpoint.get("route")

    if not base_url or not route:
        return None
    return to_full_url(base_url, route)


def get_agent_name_from_manifest(manifest: Dict[str, Any]) -> Optional[str]:
    if not isinstance(manifest, dict):
        return None
    return manifest.get("stepName") or manifest.get("step_name")


async def validate_health_check(
    httpx_client: httpx.AsyncClient,
    base_url: str,
    health_config: Any,
    auth: Optional[Dict[str, Any]],
    token: Optional[str],
    check_name: str,
) -> Dict[str, Any]:
    if not isinstance(health_config, dict):
        return {
            "valid": False,
            "reason": f"{check_name} health config missing or invalid",
            "url": None,
        }

    path = health_config.get("path")
    if not path:
        return {
            "valid": False,
            "reason": f"{check_name} health check missing path",
            "url": None,
        }

    method = str(health_config.get("method", "GET")).upper()
    expected_status_code = health_config.get("expected_status_code")
    try:
        expected_status_code = int(expected_status_code)
    except (TypeError, ValueError):
        expected_status_code = 200
    health_url = to_full_url(base_url, path)
    headers = build_auth_headers(auth, token)

    try:
        timeout_value = health_config.get("timeout_seconds", 10)
        if isinstance(timeout_value, str) and timeout_value.isdigit():
            timeout_value = int(timeout_value)
        elif isinstance(timeout_value, str):
            try:
                timeout_value = float(timeout_value)
            except ValueError:
                timeout_value = 10

        response = await httpx_client.request(method, health_url, headers=headers, timeout=timeout_value)
        actual_status = response.status_code
        valid = actual_status == expected_status_code
        return {
            "valid": valid,
            "url": health_url,
            "method": method,
            "expected_status_code": expected_status_code,
            "actual_status_code": actual_status,
            "reason": None if valid else f"Expected {expected_status_code} but got {actual_status}",
        }
    except Exception as exc:
        return {
            "valid": False,
            "url": health_url,
            "method": method,
            "expected_status_code": expected_status_code,
            "actual_status_code": None,
            "reason": f"Health check request failed: {str(exc)}",
        }


async def validate_manifest_health_checks(
    manifest: Dict[str, Any],
    auth: Optional[Dict[str, Any]],
    token: Optional[str],
) -> Dict[str, Any]:
    deployment = manifest.get("deployment") or {}
    service_endpoint = deployment.get("service_endpoint") or {}
    health = deployment.get("health") or {}

    base_url = service_endpoint.get("base_url")
    if not base_url:
        return {"valid": False, "reason": "manifest deployment.service_endpoint.base_url is missing"}

    readiness = health.get("readiness")
    liveness = health.get("liveness")

    readiness_has_path = readiness and isinstance(readiness, dict) and readiness.get("path")
    liveness_has_path = liveness and isinstance(liveness, dict) and liveness.get("path")

    if not readiness_has_path and not liveness_has_path:
        return {
            "valid": True,
            "reason": "Health checks not configured in manifest (optional)",
            "readiness": None,
            "liveness": None,
        }

    async with httpx.AsyncClient(timeout=20, follow_redirects=True) as httpx_client:
        readiness_result = await validate_health_check(httpx_client, base_url, readiness, auth, token, "readiness") if readiness_has_path else None
        liveness_result = await validate_health_check(httpx_client, base_url, liveness, auth, token, "liveness") if liveness_has_path else None

    valid = True
    reasons = []

    if readiness_has_path and readiness_result and not readiness_result.get("valid"):
        valid = False
        reasons.append(f"readiness: {readiness_result.get('reason')}")

    if liveness_has_path and liveness_result and not liveness_result.get("valid"):
        valid = False
        reasons.append(f"liveness: {liveness_result.get('reason')}")

    reason = "; ".join(r for r in reasons if r) if not valid else None

    return {
        "valid": valid,
        "readiness": readiness_result,
        "liveness": liveness_result,
        "reason": reason,
    }


def _parse_json_string(value: str) -> Optional[Any]:
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        try:
            return json.loads(value, strict=False)
        except Exception:
            return None


def extract_manifest_request_body_from_message(request_body: Any) -> Optional[Any]:
    if not isinstance(request_body, dict):
        return None

    # If the payload already looks like a JSON-RPC request or a complete A2A request,
    # do not unwrap further. The wrapper should only be removed when the top-level
    # object is a wrapper around the JSON-RPC payload.
    if request_body.get("jsonrpc") or request_body.get("method"):
        return None

    message = request_body.get("message")
    if isinstance(message, str):
        return _parse_json_string(message)
    if isinstance(message, dict):
        return message

    params = request_body.get("params")
    if isinstance(params, dict):
        message = params.get("message")
        if isinstance(message, str):
            return _parse_json_string(message)
        if isinstance(message, dict):
            return message

    return None


def get_manifest_fallback_request(manifest: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    input_output = manifest.get("input_output") or {}
    input_section = input_output.get("input") or {}
    input_prompt = input_section.get("input_prompt") or {}
    rpc = input_prompt.get("json_rpc_send_message") or {}
    chat_test = input_prompt.get("chat_test") or {}

    request_body = None
    if isinstance(rpc, dict):
        request_body = rpc.get("request_body")

    if request_body is None and isinstance(chat_test, dict):
        request_body = chat_test.get("request_body")

    if request_body is None:
        return None

    if isinstance(request_body, str):
        parsed = _parse_json_string(request_body)
        if parsed is not None:
            request_body = parsed

    if isinstance(request_body, dict) and "message" in request_body:
        message_value = request_body["message"]
        if isinstance(message_value, str):
            parsed_message = _parse_json_string(message_value)
            request_body = parsed_message if parsed_message is not None else message_value
        elif isinstance(message_value, dict):
            request_body = message_value

    if not request_body:
        return None

    return {
        "request_body": request_body,
    }


def validate_manifest_input_parameters(manifest: Dict[str, Any]) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    required_parameters: list[str] = []

    input_output = manifest.get("input_output") or {}
    input_section = input_output.get("input") or {}
    input_parameters = input_section.get("input_parameters")

    if not isinstance(input_parameters, dict):
        errors.append("Manifest input_output.input.input_parameters is missing or invalid")
        return errors, required_parameters

    required_entries = input_parameters.get("required", [])
    if required_entries is None:
        required_entries = []

    if not isinstance(required_entries, list):
        errors.append("Manifest input_output.input.input_parameters.required must be a list")
        return errors, required_parameters

    for entry in required_entries:
        param_name = None
        if isinstance(entry, dict):
            param_name = entry.get("name")
        elif isinstance(entry, str):
            param_name = entry

        if isinstance(param_name, str) and param_name.strip():
            required_parameters.append(param_name.strip())

    if not required_parameters:
        errors.append("At least one required input parameter must be present in manifest input_output.input.input_parameters.required")

    return errors, required_parameters


def is_valid_manifest_fallback_response(response: Any) -> bool:
    return (
        isinstance(response, dict)
        and bool(response.get("jsonrpc"))
        and bool(response.get("id"))
        and response.get("result") is not None
    )


def build_message_from_manifest_request_body(request_body: Any) -> Optional[Message]:
    if not isinstance(request_body, dict):
        return None

    rpc_method = request_body.get("method")
    params = request_body.get("params")
    if rpc_method == "message/send" and isinstance(params, dict):
        message = params.get("message")
    else:
        message = request_body.get("message")

    if not isinstance(message, dict):
        return None

    role = message.get("role")
    message_id = message.get("messageId") or message.get("message_id") or uuid.uuid4().hex
    parts = message.get("parts")
    if not role or not isinstance(parts, list):
        return None

    sdk_parts = []
    for part in parts:
        if not isinstance(part, dict):
            continue
        kind = str(part.get("kind", "text")).lower()
        if kind == "data":
            sdk_parts.append(DataPart(data=part.get("data")))
        else:
            text_value = part.get("text")
            if text_value is None:
                text_value = json.dumps(part, default=str)
            sdk_parts.append(TextPart(text=str(text_value)))

    if not sdk_parts:
        return None

    return Message(
        role=role,
        parts=sdk_parts,
        messageId=str(message_id),
    )


async def call_agent_with_manifest_fallback(
    manifest: Dict[str, Any],
    auth: Optional[Dict[str, Any]],
    token: Optional[str],
    agent_url: str,
    agent_card_path: Optional[str] = None,
) -> Dict[str, Any]:
    fallback = get_manifest_fallback_request(manifest)
    if not fallback:
        llm_analysis = await get_llm_analysis_for_failed_response(
            {"manifest": manifest},
            "fallback_not_configured",
        )
        return {"valid": False, "reason": "Manifest fallback request is not configured", "events": None, "llm_analysis": llm_analysis}

    if not agent_url:
        llm_analysis = await get_llm_analysis_for_failed_response(
            {"manifest": manifest},
            "missing_agent_execution_url",
        )
        return {"valid": False, "reason": "Agent URL is required for fallback request", "events": None, "llm_analysis": llm_analysis}

    # Use the extracted manifest request_body and POST it to the agent execution URL
    request_body = fallback.get("request_body")

    try:
        headers = build_auth_headers(auth, token) or {}
        # Ensure JSON content type
        if not any(k.lower() == "content-type" for k in headers.keys()):
            headers["Content-Type"] = "application/json"

        async with httpx.AsyncClient(timeout=300, follow_redirects=True, headers=headers) as httpx_client:
            resp = await httpx_client.post(agent_url, json=request_body)
            resp.raise_for_status()
            try:
                resp_json = resp.json()
            except Exception:
                resp_json = None

        if not is_valid_manifest_fallback_response(resp_json):
            llm_analysis = await get_llm_analysis_for_failed_response(
                resp_json or {},
                "invalid_fallback_response",
            )
            return {
                "valid": False,
                "url": agent_url,
                "method": "POST",
                "events": None,
                "task_state": None,
                "is_valid_message": False,
                "reason": "Fallback response did not satisfy JSON-RPC expectations",
                "llm_analysis": llm_analysis,
            }

        return {
            "valid": True,
            "url": agent_url,
            "method": "POST",
            "events": [resp_json],
            "task_state": extract_task_state({"events": [resp_json]}),
            "is_valid_message": is_valid_a2a_message_response({"events": [resp_json]}),
            "reason": None,
        }
    except Exception as exc:
        llm_analysis = await get_llm_analysis_for_failed_response(
            {},
            "missing_request_body",
        )
        return {
            "valid": False,
            "url": agent_url,
            "method": "POST",
            "events": None,
            "task_state": None,
            "is_valid_message": False,
            "reason": f"Fallback request failed: {str(exc)}",
            "llm_analysis": llm_analysis,
        }


async def get_oauth_token(
    auth: Optional[Dict[str, Any]]
) -> Optional[str]:
    if not auth or auth.get("type") != "oauth2":
        return None

    client_id = auth.get("client_id")
    client_secret = auth.get("client_secret")
    token_endpoint = auth.get("token_endpoint")
    grant_type = auth.get("grant_type", "client_credentials")
    scope = auth.get("scope")

    if not client_id or not client_secret or not token_endpoint:
        return None

    payload = {
        "grant_type": grant_type,
        "client_id": client_id,
        "client_secret": client_secret,
    }

    if scope:
        payload["scope"] = scope

    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post(
            token_endpoint,
            data=payload,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )

    response.raise_for_status()
    token_response = response.json()
    return token_response.get("access_token")


async def fetch_json(
    url: str,
    auth: Optional[Dict[str, Any]],
    token: Optional[str],
) -> Dict[str, Any]:
    headers = build_auth_headers(auth, token)
    async with httpx.AsyncClient(
        timeout=20,
        follow_redirects=True,
        headers=headers,
    ) as client:
        response = await client.get(url)

    response.raise_for_status()
    return response.json()


def validate_agent_card_with_sdk(card: Dict[str, Any]) -> tuple[bool, Optional[str]]:
    try:
        AgentCard.model_validate(card)
        return True, None

    except ImportError:
        return True, "A2A SDK AgentCard model not found; custom validation used."

    except Exception as exc:
        return False, str(exc)


def get_agent_execution_url_from_card(card: Dict[str, Any]) -> Optional[str]:
    if card.get("url"):
        return card["url"]

    supported_interfaces = get_value(
        card,
        "supportedInterfaces",
        "supported_interfaces",
    )

    if isinstance(supported_interfaces, list):
        for interface in supported_interfaces:
            if not isinstance(interface, dict):
                continue

            protocol_binding = get_value(
                interface,
                "protocolBinding",
                "protocol_binding",
            )

            if protocol_binding and str(protocol_binding).upper() == "JSONRPC":
                if interface.get("url"):
                    return interface["url"]

        for interface in supported_interfaces:
            if isinstance(interface, dict) and interface.get("url"):
                return interface["url"]

    return None


def validate_agent_card_required_fields(card: Dict[str, Any]) -> list:
    errors = []

    for field in AGENT_CARD_REQUIRED_FIELDS:
        value = card.get(field)
        if value is None or value == "" or value == []:
            errors.append(f"Missing required AgentCard field: {field}")

    if not get_value(card, "defaultInputModes", "default_input_modes"):
        errors.append("Missing required AgentCard field: defaultInputModes/default_input_modes")

    if not get_value(card, "defaultOutputModes", "default_output_modes"):
        errors.append("Missing required AgentCard field: defaultOutputModes/default_output_modes")

    if not get_agent_execution_url_from_card(card):
        errors.append("Missing required AgentCard execution URL")

    skills = card.get("skills")
    if not isinstance(skills, list) or not skills:
        errors.append("AgentCard.skills must be a non-empty list")
    else:
        seen_skill_ids = set()
        for index, skill in enumerate(skills):
            if not isinstance(skill, dict):
                errors.append(f"AgentSkill at index {index} must be an object")
                continue

            for field in AGENT_SKILL_REQUIRED_FIELDS:
                value = skill.get(field)
                if value is None or value == "":
                    errors.append(f"Missing required AgentSkill field at index {index}: {field}")

            skill_id = skill.get("id")
            if skill_id:
                if skill_id in seen_skill_ids:
                    errors.append(f"Duplicate AgentSkill id: {skill_id}")
                seen_skill_ids.add(skill_id)

    return errors


def choose_input_mode(card: Dict[str, Any]) -> str:
    modes = get_value(card, "defaultInputModes", "default_input_modes") or []
    if "application/json" in modes:
        return "application/json"
    if "text/plain" in modes:
        return "text/plain"
    return modes[0] if modes else "text/plain"


def is_streaming_enabled(card: Dict[str, Any]) -> bool:
    capabilities = card.get("capabilities") or {}
    return bool(capabilities.get("streaming"))


def get_first_skill_example(card: Dict[str, Any]) -> Optional[Any]:
    skills = card.get("skills")
    if not isinstance(skills, list):
        return None
    for skill in skills:
        if not isinstance(skill, dict):
            continue
        examples = skill.get("examples")
        if isinstance(examples, list) and examples:
            return examples[0]
        if isinstance(examples, str) and examples.strip():
            return examples.strip()
    return None


def get_validation_message_text(card: Dict[str, Any]) -> str:
    example = get_first_skill_example(card)
    if example:
        return str(example)
    return "Hello, this is an A2A marketplace validation request. Please respond."


def build_json_validation_payload(card: Dict[str, Any]) -> Dict[str, Any]:
    example = get_first_skill_example(card)
    if isinstance(example, dict):
        return example
    return {
        "input": str(example) if example else "Hello, this is an A2A marketplace validation request. Please respond.",
        "session_id": f"validation-{uuid.uuid4().hex}",
        "reset_session": True,
    }


def normalize_state(state: Any) -> Optional[str]:
    if state is None:
        return None
    if hasattr(state, "value"):
        return state.value
    state_str = str(state)
    if "." in state_str:
        state_str = state_str.split(".")[-1]
    return state_str.replace("_", "-").lower()


def safe_model_dump(obj: Any) -> Any:
    if isinstance(obj, tuple):
        return [
            safe_model_dump(item)
            for item in obj
            if item is not None
        ]
    if hasattr(obj, "model_dump"):
        return obj.model_dump(mode="json", exclude_none=True)
    if hasattr(obj, "dict"):
        return obj.dict(exclude_none=True)
    return str(obj)


def extract_task_state_from_obj(obj: Any) -> Optional[str]:
    if not isinstance(obj, dict):
        return None
    task = obj.get("task")
    if isinstance(task, dict):
        status = task.get("status") or {}
        if isinstance(status, dict) and status.get("state"):
            return normalize_state(status.get("state"))
    status_update = obj.get("status_update")
    if isinstance(status_update, dict):
        status = status_update.get("status") or {}
        if isinstance(status, dict) and status.get("state"):
            return normalize_state(status.get("state"))
    status = obj.get("status") or {}
    if isinstance(status, dict) and status.get("state"):
        return normalize_state(status.get("state"))
    result = obj.get("result")
    if isinstance(result, dict):
        return extract_task_state_from_obj(result)
    return None


def extract_task_state(agent_response: Dict[str, Any]) -> Optional[str]:
    events = agent_response.get("events")
    if isinstance(events, list):
        latest_state = None
        for event in events:
            state = extract_task_state_from_obj(event)
            if state:
                latest_state = state
        return latest_state
    return extract_task_state_from_obj(agent_response)


def is_valid_a2a_message_obj(obj: Any) -> bool:
    if not isinstance(obj, dict):
        return False
    message = obj.get("message")
    if isinstance(message, dict):
        parts = message.get("parts")
        return (
            bool(message.get("message_id") or message.get("messageId"))
            and bool(message.get("role"))
            and isinstance(parts, list)
        )
    result = obj.get("result")
    if isinstance(result, dict):
        if result.get("kind") == "message":
            parts = result.get("parts")
            return (
                bool(result.get("messageId") or result.get("message_id"))
                and bool(result.get("role"))
                and isinstance(parts, list)
            )
    if obj.get("kind") == "message":
        parts = obj.get("parts")
        return (
            bool(obj.get("messageId") or obj.get("message_id"))
            and bool(obj.get("role"))
            and isinstance(parts, list)
        )
    return False


def is_valid_a2a_message_response(agent_response: Dict[str, Any]) -> bool:
    events = agent_response.get("events")
    if isinstance(events, list):
        return any(is_valid_a2a_message_obj(event) for event in events)
    return is_valid_a2a_message_obj(agent_response)


def get_response_kind(agent_response: Dict[str, Any], task_state: Optional[str]) -> str:
    if task_state in VALID_TASK_STATES:
        return "task"
    if is_valid_a2a_message_response(agent_response):
        return "message"
    return "unknown"


async def call_agent_with_a2a_sdk(
    card: Dict[str, Any],
    auth: Optional[Dict[str, Any]],
    token: Optional[str],
) -> Dict[str, Any]:
    headers = build_auth_headers(auth, token)
    input_mode = choose_input_mode(card)
    message_text = get_validation_message_text(card)
    json_payload = build_json_validation_payload(card)

    public_card = AgentCard.model_validate(card)

    async with httpx.AsyncClient(
        headers=headers,
        timeout=60,
        follow_redirects=True,
    ) as httpx_client:
        client = ClientFactory(
            config=ClientConfig(
                streaming=is_streaming_enabled(card),
                httpx_client=httpx_client,
            )
        ).create(public_card)

        if input_mode == "application/json":
            message = Message(
                role="user",
                parts=[DataPart(data=json_payload)],
                messageId=uuid.uuid4().hex,
            )
        else:
            message = Message(
                role="user",
                parts=[TextPart(text=message_text)],
                messageId=uuid.uuid4().hex,
            )

        events = []
        try:
            async for chunk in client.send_message(message):
                dumped = safe_model_dump(chunk)
                if isinstance(dumped, list):
                    events.extend(dumped)
                else:
                    events.append(dumped)
        except Exception:
            raise
        finally:
            try:
                await client.close()
            except Exception:
                pass

    return {
        "events": events,
        "message_text": message_text,
        "json_payload": json_payload if input_mode == "application/json" else None,
    }


def build_agent_response_summary(
    agent_response: Dict[str, Any],
    task_state: Optional[str],
) -> Dict[str, Any]:
    events = agent_response.get("events", [])
    return {
        "event_count": len(events) if isinstance(events, list) else 0,
        "final_task_state": task_state,
        "message_text": agent_response.get("message_text"),
        "json_payload": agent_response.get("json_payload"),
        "response_kind": get_response_kind(agent_response, task_state),
    }


async def validate_a2a_agent_service(
    a2a_config: Dict[str, Any],
    agent_name: Optional[str] = None,
    manifest_file: Optional[Any] = None,
    user_token: Optional[str] = None,
) -> Dict[str, Any]:
    try:
        input_data = a2a_config if isinstance(a2a_config, dict) else json.loads(a2a_config)
        deployment = input_data.get("deployment", {})
        agent_as_a2a = deployment.get("agentAsA2A", {})

        common_response_data = {
            "agentName": agent_name,
            "agentMode": "A2A",
        }

        manifest_data = manifest_file if manifest_file is not None else input_data.get("manifestFile")
        if manifest_data is None:
            llm_analysis = await get_llm_analysis_for_failed_response(
                {},
                "missing_manifest_file",
            )
            return response_obj(
                400,
                "Manifest file is required for A2A validation",
                {**common_response_data, "field": "manifestFile", "llm_analysis": llm_analysis},
            )

        if isinstance(manifest_data, str):
            try:
                manifest_data = json.loads(manifest_data)
            except Exception as exc:
                llm_analysis = await get_llm_analysis_for_failed_response(
                    {"error": str(exc)},
                    "invalid_manifest_json",
                )
                return response_obj(
                    400,
                    "Unable to parse manifestFile JSON",
                    {**common_response_data, "error": str(exc), "llm_analysis": llm_analysis},
                )

        if not isinstance(manifest_data, dict):
            llm_analysis = await get_llm_analysis_for_failed_response(
                {"manifest_data": str(manifest_data)},
                "manifest_not_object",
            )
            return response_obj(
                400,
                "manifestFile must be a JSON object",
                {**common_response_data, "field": "manifestFile", "llm_analysis": llm_analysis},
            )

        input_parameter_errors, required_parameters = validate_manifest_input_parameters(manifest_data)
        if input_parameter_errors:
            llm_analysis = await get_llm_analysis_for_failed_response(
                {
                    "errors": input_parameter_errors,
                    "required_parameters": required_parameters,
                },
                "missing_input_parameters",
            )
            return response_obj(
                400,
                "Manifest input parameter validation failed",
                {
                    **common_response_data,
                    "errors": input_parameter_errors,
                    "required_parameters": required_parameters,
                    "llm_analysis": llm_analysis,
                },
            )

        if not agent_name:
            agent_name = get_agent_name_from_manifest(manifest_data)

        common_response_data = {
            "agentName": agent_name,
            "agentMode": "A2A",
            "required_parameters": required_parameters,
        }

        if not agent_as_a2a.get("enabled", False):
            llm_analysis = await get_llm_analysis_for_failed_response(
                {"deployment": deployment},
                "a2a_not_enabled",
            )
            return response_obj(
                400,
                "A2A is not enabled in input JSON",
                {**common_response_data, "field": "deployment.agentAsA2A.enabled", "llm_analysis": llm_analysis},
            )

        server = agent_as_a2a.get("server", {})
        agent_card_url = server.get("agent_card_path_url")

        manifest_agent_url = build_manifest_url_from_manifest(manifest_data)
        if not manifest_agent_url:
            llm_analysis = await get_llm_analysis_for_failed_response(
                {"manifest": manifest_data},
                "invalid_manifest_invocation_url",
            )
            return response_obj(
                400,
                "Manifest invocation endpoint is missing or invalid",
                {**common_response_data, "manifest_agent_url": manifest_agent_url, "llm_analysis": llm_analysis},
            )

        if not agent_card_url:
            llm_analysis = await get_llm_analysis_for_failed_response(
                {"server": server},
                "missing_agent_card_path_url",
            )
            return response_obj(
                400,
                "Missing deployment.agentAsA2A.server.agent_card_path_url",
                {**common_response_data, "llm_analysis": llm_analysis},
            )

        submitted_agent_url = manifest_agent_url

        auth = None
        token = None

        if not agent_name:
            llm_analysis = await get_llm_analysis_for_failed_response(
                {},
                "missing_agent_name",
            )
            return response_obj(
                400,
                "agentName is required for A2A validation and auth lookup",
                {**common_response_data, "field": "agentName", "llm_analysis": llm_analysis},
            )

        db_pool = await get_db_pool()
        if hasattr(db_pool, "error"):
            llm_analysis = await get_llm_analysis_for_failed_response(
                {"error": getattr(db_pool, 'error', str(db_pool))},
                "db_connection_error",
            )
            return response_obj(
                500,
                "Unable to connect to DB to fetch agent auth",
                {"error": getattr(db_pool, 'error', str(db_pool)), "llm_analysis": llm_analysis},
            )

        auth_record = await get_auth_by_agent_name(db_pool, agent_name)
        if not auth_record:
            llm_analysis = await get_llm_analysis_for_failed_response(
                {"agent_name": agent_name},
                "auth_record_not_found",
            )
            return response_obj(
                404,
                "No auth configuration found for agent",
                {"agent_name": agent_name, "llm_analysis": llm_analysis},
            )

        token_type = (auth_record.get("token_type") or "service-account-token").strip().lower()

        if token_type == "user-token":
            if not user_token:
                llm_analysis = await get_llm_analysis_for_failed_response(
                    {"agent_name": agent_name, "token_type": token_type},
                    "missing_user_token",
                )
                return response_obj(
                    400,
                    "token is required when agent auth token_type is 'user-token'",
                    {**common_response_data, "field": "token", "llm_analysis": llm_analysis},
                )

            auth = {"type": "bearer_token", "token": user_token}
            token = user_token

        elif token_type == "service-account-token":
            auth_type = (auth_record.get("auth_type") or "").lower()

            if auth_type in ["jwt", "bearer"]:
                token = auth_record.get("token") or auth_record.get("access_token")
                auth = {"type": "bearer_token", "token": token}

            elif auth_type == "api_key":
                api_key = auth_record.get("token") or auth_record.get("api_key")
                header_name = auth_record.get("header_name") or auth_record.get("header") or "x-api-key"
                auth = {"type": "api_key", "api_key": api_key, "header_name": header_name}

            elif auth_type in ["oauth", "oauth2"]:
                try:
                    token = await fetch_oauth_token(auth_record)
                    auth = {
                        "type": "oauth2",
                        "client_id": auth_record.get("client_id"),
                        "client_secret": auth_record.get("client_secret"),
                        "token_endpoint": auth_record.get("token_endpoint"),
                        "scope": auth_record.get("client_scope"),
                    }
                except Exception as exc:
                    llm_analysis = await get_llm_analysis_for_failed_response(
                        {"error": str(exc)},
                        "oauth_token_fetch_failed",
                    )
                    return response_obj(
                        500,
                        "Failed to fetch OAuth token for agent auth record",
                        {"error": str(exc), "llm_analysis": llm_analysis},
                    )

            else:
                llm_analysis = await get_llm_analysis_for_failed_response(
                    {"auth_type": auth_type},
                    "unsupported_auth_type",
                )
                return response_obj(
                    400,
                    "Unsupported auth_type in agent auth record",
                    {"auth_type": auth_type, "llm_analysis": llm_analysis},
                )

        else:
            llm_analysis = await get_llm_analysis_for_failed_response(
                {"agent_name": agent_name, "token_type": token_type},
                "unsupported_token_type",
            )
            return response_obj(
                400,
                "Unsupported token_type in agent auth record",
                {"token_type": token_type, "llm_analysis": llm_analysis},
            )

        try:
            agent_card = await fetch_json(agent_card_url, auth, token)
        except Exception as exc:
            llm_analysis = await get_llm_analysis_for_failed_response(
                {"error": str(exc)},
                "agent_card_unreachable",
            )
            return response_obj(
                400,
                "Agent card endpoint is not accessible",
                {"agent_card_url": agent_card_url, "error": str(exc), "llm_analysis": llm_analysis},
            )

        sdk_valid, sdk_error = validate_agent_card_with_sdk(agent_card)
        if not sdk_valid:
            llm_analysis = await get_llm_analysis_for_failed_response(
                {"sdk_error": sdk_error},
                "invalid_agent_card",
            )
            return response_obj(
                400,
                "Agent card failed A2A SDK validation",
                {"agent_card_url": agent_card_url, "error": sdk_error, "llm_analysis": llm_analysis},
            )

        required_field_errors = validate_agent_card_required_fields(agent_card)
        if required_field_errors:
            llm_analysis = await get_llm_analysis_for_failed_response(
                {"missing_fields": required_field_errors},
                "missing_required_fields",
            )
            return response_obj(
                400,
                "Agent card required field validation failed",
                {**common_response_data, "errors": required_field_errors, "agent_card": agent_card, "llm_analysis": llm_analysis},
            )

        agent_url = get_agent_execution_url_from_card(agent_card)
        if not agent_url:
            llm_analysis = await get_llm_analysis_for_failed_response(
                {"agent_card": agent_card},
                "missing_agent_execution_url",
            )
            return response_obj(
                400,
                "Agent execution URL not found in Agent Card",
                {
                    **common_response_data,
                    "submitted_agent_url": submitted_agent_url,
                    "agent_card_url": agent_card_url,
                    "llm_analysis": llm_analysis,
                },
            )

        normalized_agent_url = normalize_url(agent_url)
        normalized_manifest_url = normalize_url(manifest_agent_url)
        if normalized_agent_url != normalized_manifest_url:
            llm_analysis = await get_llm_analysis_for_failed_response(
                {"agent_card_url": agent_url, "manifest_url": manifest_agent_url},
                "url_mismatch",
            )
            return response_obj(
                422,
                "Agent Card execution URL does not match manifest invocation URL",
                {
                    **common_response_data,
                    "agent_card_execution_url": agent_url,
                    "agent_manifest_url": manifest_agent_url,
                    "llm_analysis": llm_analysis,
                },
            )

        endpoint_warning = None
        if submitted_agent_url.rstrip("/") != agent_url.rstrip("/"):
            endpoint_warning = {
                "warning": "Submitted agent endpoint differs from Agent Card URL. Using Agent Card URL for validation.",
                "submitted_agent_url": submitted_agent_url,
                "agent_card_execution_url": agent_url,
            }

        manifest_health_result = await validate_manifest_health_checks(manifest_data, auth, token)
        if not manifest_health_result.get("valid", False):
            llm_analysis = await get_llm_analysis_for_failed_response(
                manifest_health_result,
                "health_check_failed",
            )
            return response_obj(
                422,
                "Agent manifest health checks failed",
                {
                    **common_response_data,
                    "agent_card_execution_url": agent_url,
                    "agent_manifest_url": manifest_agent_url,
                    "manifest_health_result": manifest_health_result,
                    "llm_analysis": llm_analysis,
                },
            )

        input_mode = choose_input_mode(agent_card)
        streaming = is_streaming_enabled(agent_card)
        skill_example_used = get_first_skill_example(agent_card)
        validation_message_text = get_validation_message_text(agent_card)
        fallback_available = get_manifest_fallback_request(manifest_data) is not None

        try:
            agent_response = await call_agent_with_a2a_sdk(
                card=agent_card,
                auth=auth,
                token=token,
            )
        except Exception as exc:
            if fallback_available:
                fallback_result = await call_agent_with_manifest_fallback(manifest_data, auth, token, agent_url)
                if fallback_result.get("valid"):
                    return response_obj(
                        200,
                        "A2A agent validated successfully via manifest fallback",
                        {
                            **common_response_data,
                            "submitted_agent_url": submitted_agent_url,
                            "agent_card_execution_url": agent_url,
                            "agent_card_url": agent_card_url,
                            "agent_manifest_url": manifest_agent_url,
                            "streaming": streaming,
                            "input_mode": input_mode,
                            "skill_example_used": skill_example_used,
                            "validation_message_text": validation_message_text,
                            "endpoint_warning": endpoint_warning,
                            "manifest_health_result": manifest_health_result,
                            "fallback_result": fallback_result,
                        },
                    )
            else:
                fallback_result = {
                    "valid": False,
                    "reason": "Manifest request_body not present; fallback not attempted",
                    "events": None,
                }

            llm_analysis = await get_llm_analysis_for_failed_response(
                {"error": str(exc), "fallback_result": fallback_result},
                "sdk_send_failed",
            )
            return response_obj(
                400,
                "A2A SDK failed to send validation message to agent",
                {
                    **common_response_data,
                    "submitted_agent_url": submitted_agent_url,
                    "agent_card_execution_url": agent_url,
                    "agent_card_url": agent_card_url,
                    "agent_manifest_url": manifest_agent_url,
                    "streaming": streaming,
                    "input_mode": input_mode,
                    "skill_example_used": skill_example_used,
                    "validation_message_text": validation_message_text,
                    "endpoint_warning": endpoint_warning,
                    "manifest_health_result": manifest_health_result,
                    "fallback_result": fallback_result,
                    "error": str(exc),
                    "llm_analysis": llm_analysis,
                },
            )

        task_state = extract_task_state(agent_response)
        is_valid_message = is_valid_a2a_message_response(agent_response)
        response_kind = get_response_kind(agent_response, task_state)
        agent_response_summary = build_agent_response_summary(agent_response, task_state)

        if task_state not in VALID_TASK_STATES and not is_valid_message:
            if fallback_available:
                fallback_result = await call_agent_with_manifest_fallback(manifest_data, auth, token, agent_url)
                if fallback_result.get("valid"):
                    return response_obj(
                        200,
                        "A2A agent validated successfully via manifest fallback",
                        {
                            **common_response_data,
                            "submitted_agent_url": submitted_agent_url,
                            "agent_card_execution_url": agent_url,
                            "agent_card_url": agent_card_url,
                            "agent_manifest_url": manifest_agent_url,
                            "streaming": streaming,
                            "input_mode": input_mode,
                            "response_kind": response_kind,
                            "task_state": task_state,
                            "skill_example_used": skill_example_used,
                            "validation_message_text": validation_message_text,
                            "sdk_warning": sdk_error,
                            "endpoint_warning": endpoint_warning,
                            "manifest_health_result": manifest_health_result,
                            "agent_response_summary": agent_response_summary,
                            "raw_agent_response": agent_response,
                            "fallback_result": fallback_result,
                        },
                    )
            else:
                fallback_result = {
                    "valid": False,
                    "reason": "Manifest request_body not present; fallback not attempted",
                    "events": None,
                }

            # Get LLM analysis for the invalid response
            llm_analysis = await get_llm_analysis_for_failed_response(
                agent_response,
                "invalid_task_state",
            )

            return response_obj(
                422,
                "Agent responded, but response is not a valid task or message",
                {
                    **common_response_data,
                    "submitted_agent_url": submitted_agent_url,
                    "agent_card_execution_url": agent_url,
                    "agent_card_url": agent_card_url,
                    "task_state": task_state,
                    "allowed_states": list(VALID_TASK_STATES),
                    "response_kind": response_kind,
                    "streaming": streaming,
                    "input_mode": input_mode,
                    "skill_example_used": skill_example_used,
                    "validation_message_text": validation_message_text,
                    "agent_response_summary": agent_response_summary,
                    "raw_agent_response": agent_response,
                    "endpoint_warning": endpoint_warning,
                    "fallback_result": fallback_result,
                    "llm_analysis": llm_analysis,
                },
            )

        return response_obj(
            200,
            "A2A agent validated successfully",
            {
                **common_response_data,
                "submitted_agent_url": submitted_agent_url,
                "agent_card_execution_url": agent_url,
                "agent_card_url": agent_card_url,
                "agent_manifest_url": manifest_agent_url,
                "streaming": streaming,
                "input_mode": input_mode,
                "response_kind": response_kind,
                "task_state": task_state,
                "skill_example_used": skill_example_used,
                "validation_message_text": validation_message_text,
                "sdk_warning": sdk_error,
                "endpoint_warning": endpoint_warning,
                "manifest_health_result": manifest_health_result,
                "agent_response_summary": agent_response_summary,
                "raw_agent_response": agent_response,
            },
        )

    except Exception as exc:
        llm_analysis = await get_llm_analysis_for_failed_response(
            {"error": str(exc)},
            "unexpected_error",
        )
        return response_obj(500, "Unexpected validation error", {**common_response_data, "error": str(exc), "llm_analysis": llm_analysis})


