import json
import uuid
import re
from typing import Any, Dict, Optional

import httpx
from a2a.client import A2ACardResolver
from a2a.client.client import ClientConfig
from a2a.client.client_factory import ClientFactory
from a2a.utils.constants import AGENT_CARD_WELL_KNOWN_PATH
from connector.database.postgresConnector import get_db_pool
from services.agentAuthenticationServicegraphql import get_auth_by_agent_name
from services.appConfigServicegraphql import get_config_by_type_and_name
from services.mcpOnlyValidatorService import fetch_oauth_token
from litellm import acompletion

VALID_TASK_STATES = {
    "submitted",
    "working",
    "completed",
    "input-required",
    "failed",
    "canceled",
    "rejected",
}

TASK_STATE_MAP = {
    "submitted": "submitted",
    "working": "working",
    "completed": "completed",
    "input-required": "input-required",
    "auth-required": "auth-required",
    "failed": "failed",
    "canceled": "canceled",
    "cancelled": "canceled",
    "rejected": "rejected",
    "SUBMITTED": "submitted",
    "WORKING": "working",
    "COMPLETED": "completed",
    "INPUT_REQUIRED": "input-required",
    "AUTH_REQUIRED": "auth-required",
    "FAILED": "failed",
    "CANCELED": "canceled",
    "CANCELLED": "canceled",
    "REJECTED": "rejected",
    "TASK_STATE_SUBMITTED": "submitted",
    "TASK_STATE_WORKING": "working",
    "TASK_STATE_COMPLETED": "completed",
    "TASK_STATE_INPUT_REQUIRED": "input-required",
    "TASK_STATE_AUTH_REQUIRED": "auth-required",
    "TASK_STATE_FAILED": "failed",
    "TASK_STATE_CANCELED": "canceled",
    "TASK_STATE_REJECTED": "rejected",
}

SUPPORTED_A2A_PROTOCOL_VERSIONS = {"1.0", "0.3"}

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


async def parse_json_object(value: Any, field_name: str) -> Dict[str, Any]:
    """Parse dict, JSON string/bytes, or a GraphQL upload into a JSON object."""
    if value is None:
        raise ValueError(f"{field_name} is required")

    if isinstance(value, dict):
        return value

    if isinstance(value, bytes):
        value = value.decode("utf-8")
    elif hasattr(value, "read"):
        content = value.read()
        if hasattr(content, "__await__"):
            content = await content
        if isinstance(content, bytes):
            content = content.decode("utf-8")
        value = content

    if not isinstance(value, str):
        raise ValueError(
            f"{field_name} must be a JSON object, JSON string, bytes, or uploaded JSON file"
        )

    parsed = json.loads(value)
    if not isinstance(parsed, dict):
        raise ValueError(f"{field_name} must contain a JSON object")
    return parsed


def validate_manifest_structure(manifest: Dict[str, Any]) -> list:
    """Validate marketplace manifest independently from the remote A2A Agent Card."""
    errors = []

    if not isinstance(manifest, dict):
        return ["Manifest must be a JSON object"]

    asset_type = manifest.get("assetType")
    if asset_type is not None and str(asset_type).strip().lower() != "agent":
        errors.append("Manifest assetType must be Agent")

    contribution_type = manifest.get("contributionType")
    if contribution_type is not None and str(contribution_type).strip().lower() != "deployed":
        errors.append("Manifest contributionType must be Deployed")

    if not get_agent_name_from_manifest(manifest):
        errors.append("Manifest stepName or step_name is required")

    deployment = manifest.get("deployment")
    if not isinstance(deployment, dict):
        errors.append("Manifest deployment must be an object")
        return errors

    service_endpoint = deployment.get("service_endpoint")
    if not isinstance(service_endpoint, dict):
        errors.append("Manifest deployment.service_endpoint must be an object")
    elif not service_endpoint.get("base_url"):
        errors.append("Manifest deployment.service_endpoint.base_url is required")

    invocation_endpoint = deployment.get("invocation_endpoint")
    if not isinstance(invocation_endpoint, dict):
        errors.append("Manifest deployment.invocation_endpoint must be an object")
    elif not invocation_endpoint.get("route"):
        errors.append("Manifest deployment.invocation_endpoint.route is required")

    return errors


def normalize_protocol_version(version: Any) -> Optional[str]:
    if version is None:
        return None
    value = str(version).strip()
    if value.startswith("1."):
        return "1.0"
    if value.startswith("0.3"):
        return "0.3"
    return None


def detect_a2a_protocol_version(card: Dict[str, Any]) -> Optional[str]:
    """Detect protocol version only from the fetched Agent Card response."""
    if not isinstance(card, dict):
        return None

    interfaces = get_value(card, "supportedInterfaces", "supported_interfaces")
    if isinstance(interfaces, list) and interfaces:
        detected_versions = set()
        for interface in interfaces:
            if not isinstance(interface, dict):
                continue
            version = normalize_protocol_version(
                get_value(interface, "protocolVersion", "protocol_version")
            )
            if version:
                detected_versions.add(version)

        if "1.0" in detected_versions:
            return "1.0"
        if "0.3" in detected_versions:
            return "0.3"

        # supportedInterfaces without a supported protocolVersion is malformed.
        return None

    top_level_version = normalize_protocol_version(
        get_value(card, "protocolVersion", "protocol_version")
    )
    if top_level_version:
        return top_level_version

    # Structural compatibility for older v0.3 cards that omitted protocolVersion.
    if card.get("url") and (
        get_value(card, "preferredTransport", "preferred_transport") is not None
        or get_value(card, "additionalInterfaces", "additional_interfaces") is not None
    ):
        return "0.3"

    return None


def get_selected_interface_details(
    card: Dict[str, Any],
    protocol_version: str,
) -> Dict[str, Optional[str]]:
    """Select an interface only after the Agent Card version is detected."""
    if protocol_version == "1.0":
        interfaces = get_value(card, "supportedInterfaces", "supported_interfaces")
        if not isinstance(interfaces, list):
            return {"url": None, "binding": None, "version": None}

        candidates = []
        for interface in interfaces:
            if not isinstance(interface, dict):
                continue
            version = normalize_protocol_version(
                get_value(interface, "protocolVersion", "protocol_version")
            )
            url = interface.get("url")
            binding = get_value(interface, "protocolBinding", "protocol_binding")
            if version == "1.0" and url and binding:
                candidates.append({
                    "url": str(url),
                    "binding": str(binding).upper(),
                    "version": "1.0",
                })

        for candidate in candidates:
            if candidate["binding"] == "JSONRPC":
                return candidate
        return candidates[0] if candidates else {"url": None, "binding": None, "version": None}

    if protocol_version == "0.3":
        if card.get("url"):
            return {
                "url": str(card["url"]),
                "binding": str(
                    get_value(card, "preferredTransport", "preferred_transport") or "JSONRPC"
                ).upper(),
                "version": "0.3",
            }

        interfaces = get_value(card, "additionalInterfaces", "additional_interfaces")
        if isinstance(interfaces, list):
            for interface in interfaces:
                if isinstance(interface, dict) and interface.get("url"):
                    return {
                        "url": str(interface["url"]),
                        "binding": str(
                            get_value(
                                interface,
                                "transport",
                                "protocolBinding",
                                "protocol_binding",
                            ) or "JSONRPC"
                        ).upper(),
                        "version": "0.3",
                    }

    return {"url": None, "binding": None, "version": None}


def parse_agent_card_for_sdk(card: Dict[str, Any], protocol_version: str) -> Any:
    if protocol_version == "0.3":
        from a2a.compat.v0_3.conversions import to_core_agent_card
        from a2a.compat.v0_3.types import AgentCard as V03AgentCard

        compat_card = V03AgentCard.model_validate(card)
        return to_core_agent_card(compat_card)

    from google.protobuf.json_format import ParseDict
    from a2a.types import AgentCard

    # v1.0 uses supportedInterfaces for execution URLs; top-level url is a v0.3 concept
    if not card.get("url"):
        interfaces = card.get("supportedInterfaces") or card.get("supported_interfaces") or []
        fallback_url = next((i["url"] for i in interfaces if isinstance(i, dict) and i.get("url")), None)
        if fallback_url:
            card = {**card, "url": fallback_url}

    return ParseDict(card, AgentCard(), ignore_unknown_fields=True)


def build_core_message(
    input_mode: str,
    message_text: str,
    json_payload: Dict[str, Any],
) -> Any:
    """Build an A2A v1 core Message.

    a2a-sdk 1.x removed the legacy TextPart and DataPart wrapper classes.
    Content is assigned directly to the unified Part protobuf message.
    The SDK compatibility transport converts this core message to the
    v0.3 wire format when a v0.3 interface is selected.
    """
    from google.protobuf.json_format import ParseDict
    from google.protobuf.struct_pb2 import Value
    from a2a.types import Message, Part, Role

    role = getattr(Role, "ROLE_USER", 1)

    if input_mode == "application/json":
        data_value = ParseDict(json_payload, Value())
        part = Part(data=data_value)
    else:
        part = Part(text=str(message_text))

    return Message(
        role=role,
        parts=[part],
        message_id=uuid.uuid4().hex,
    )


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
            print(f"Database pool error: {str(db_pool)}")
            return None

        llm_config = await get_config_by_type_and_name(db_pool, "LLM", "LITELLM")

        if not llm_config:
            print("LiteLLM configuration not found in the configuration store.")
            return None

        return llm_config

    except Exception as exc:
        # Log the error but don't fail - execution continues without LLM analysis
        print(f"Failed to fetch LLM config: {str(exc)}")
        return None


async def get_llm_analysis_for_failed_response(
    response: Dict[str, Any],
    failure_context: str,
    protocol_version: Optional[str] = None,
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

        # v1.0 uses proto enum names; v0.3 uses lowercase-hyphenated strings — keep them distinct in guidance
        if protocol_version == "1.0":
            task_state_remediation = (
                "For A2A v1.0, task.status.state must be a valid lf.a2a.v1.TaskState proto enum name: "
                "TASK_STATE_SUBMITTED, TASK_STATE_WORKING, TASK_STATE_COMPLETED, TASK_STATE_INPUT_REQUIRED, "
                "TASK_STATE_AUTH_REQUIRED, TASK_STATE_FAILED, TASK_STATE_CANCELED, TASK_STATE_REJECTED. "
                "Do NOT use v0.3-style lowercase-hyphenated strings such as 'completed' or 'working' — "
                "those are invalid for v1.0 proto deserialization and will cause a hard SDK parse failure."
            )
            sdk_failed_remediation = (
                "The A2A v1.0 SDK failed while sending or parsing the validation message. "
                "The most common cause is task.status.state being set to a v0.3-style lowercase string "
                "(e.g. 'completed') instead of the required lf.a2a.v1.TaskState proto enum name "
                "(TASK_STATE_COMPLETED, TASK_STATE_WORKING, TASK_STATE_SUBMITTED, etc.). "
                "Also verify the agent's supportedInterfaces entry has a valid url and protocolBinding set to JSONRPC."
            )
        elif protocol_version == "0.3":
            task_state_remediation = (
                "For A2A v0.3, task.status.state must be a lowercase-hyphenated string: "
                "submitted, working, completed, input-required, auth-required, failed, canceled, rejected. "
                "Do NOT use v1.0 proto enum names such as TASK_STATE_COMPLETED — those are invalid for v0.3."
            )
            sdk_failed_remediation = (
                "The A2A v0.3 SDK failed while sending the validation message. "
                "Verify the agent returns a valid JSON-RPC 2.0 response with jsonrpc, id, and result fields. "
                "Ensure task.status.state uses lowercase-hyphenated strings: submitted, working, completed, etc."
            )
        else:
            task_state_remediation = (
                "The agent returned an unrecognized task state. "
                "For v1.0 agents use proto enum names: TASK_STATE_SUBMITTED, TASK_STATE_WORKING, TASK_STATE_COMPLETED, etc. "
                "For v0.3 agents use lowercase-hyphenated strings: submitted, working, completed, etc. "
                "Do not mix the two formats."
            )
            sdk_failed_remediation = (
                "The A2A SDK failed while sending the validation message. "
                "Please verify the agent endpoint, network connectivity, and agent card configuration."
            )

        # Build context-aware remediation guidance
        remediation_guidance = {
            "agent_card_unreachable": "The agent card endpoint is not reachable. Please validate the agent card URL is correct and the agent service is running. If the endpoint requires authentication, confirm that the configured auth credentials are valid.",
            "missing_required_fields": "Required fields are missing from the agent card. Please check the agent card includes all mandatory fields: name, description, version, skills, capabilities, defaultInputModes, defaultOutputModes, and a valid execution URL.",
            "invalid_agent_card": "The agent card failed validation against the A2A SDK. Please review the agent card structure and ensure it complies with A2A protocol specifications.",
            "missing_request_body": "The manifest file is missing a request body in the fallback configuration. Please provide a valid JSON-RPC request body in the manifest's input_output.input.input_prompt.json_rpc_send_message.request_body field.",
            "invalid_fallback_response": "The agent response does not conform to JSON-RPC 2.0 format or is missing required fields (jsonrpc, id, result). Please verify the agent is returning valid JSON-RPC responses.",
            "invalid_task_state": task_state_remediation,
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
            "missing_agent_execution_url": "The agent card does not contain an execution URL. Please ensure the agent card includes a valid execution URL for the agent.",
            "fallback_not_configured": "The manifest does not configure a fallback JSON-RPC request body. Please add input_output.input.input_prompt.json_rpc_send_message.request_body to the manifest.",
            "sdk_send_failed": sdk_failed_remediation,
            "unexpected_error": "An unexpected internal error occurred during validation. Please review the error details and check the validation flow.",
        }

        remediation = remediation_guidance.get(failure_context, "Please review the agent implementation and validation errors above.")

        # protocol_version line ensures the LLM tailors its fix to the correct A2A wire format
        prompt = f"""
You are an expert at helping users fix A2A (Agent-to-Agent) protocol validation failures.

A validation check failed: {failure_context}
Agent Protocol Version: {protocol_version or "unknown (not yet detected)"}

Here is the response/data that was returned (sensitive data redacted):
{json.dumps(scrubbed_response, indent=2)}

Remediation guidance for this type of failure:
{remediation}

Based on the failure type, protocol version, and response data above, provide a concise, actionable message (2-3 sentences) that:
1. Clearly states what the user needs to fix
2. Explains WHY it's causing the validation to fail
3. Gives specific next steps to resolve it (tailored to the protocol version)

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

    except Exception as exc:
        # If LLM analysis fails, log but don't fail the entire validation
        print(f"LLM analysis failed: {str(exc)}")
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


def get_manifest_fallback_request(manifest: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    input_output = manifest.get("input_output") or {}
    input_section = input_output.get("input") or {}
    input_prompt = input_section.get("input_prompt") or {}
    rpc = input_prompt.get("json_rpc_send_message") or {}

    if not isinstance(rpc, dict):
        return None

    request_body = rpc.get("request_body")
    if not request_body:
        return None

    return {
        "request_body": request_body,
    }


def is_valid_manifest_fallback_response(response: Any) -> bool:
    return (
        isinstance(response, dict)
        and bool(response.get("jsonrpc"))
        and bool(response.get("id"))
        and response.get("result") is not None
    )


def build_message_from_manifest_request_body(request_body: Any) -> Optional[Any]:
    if not isinstance(request_body, dict):
        return None

    rpc_method = request_body.get("method")
    params = request_body.get("params")
    if rpc_method in {
        "message/send",
        "message/stream",
        "SendMessage",
        "SendStreamingMessage",
    } and isinstance(params, dict):
        message = params.get("message")
    else:
        message = request_body.get("message")

    if not isinstance(message, dict):
        return None

    parts = message.get("parts")
    if not isinstance(parts, list) or not parts:
        return None

    first_part = parts[0] if isinstance(parts[0], dict) else {}
    if first_part.get("data") is not None:
        payload = first_part.get("data")
        if not isinstance(payload, dict):
            payload = {"value": payload}
        return build_core_message("application/json", "", payload)

    text_value = first_part.get("text")
    if text_value is None:
        text_value = json.dumps(first_part, default=str)
    return build_core_message("text/plain", str(text_value), {})


async def call_agent_with_manifest_fallback(
    manifest: Dict[str, Any],
    auth: Optional[Dict[str, Any]],
    token: Optional[str],
    agent_url: str,
    agent_card_path: Optional[str] = None,
    protocol_version: Optional[str] = None,
) -> Dict[str, Any]:
    fallback = get_manifest_fallback_request(manifest)
    if not fallback:
        llm_analysis = await get_llm_analysis_for_failed_response(
            {"manifest": manifest},
            "fallback_not_configured",
            protocol_version=protocol_version,
        )
        return {"valid": False, "reason": "Manifest fallback request is not configured", "events": None, "llm_analysis": llm_analysis}

    if not agent_url:
        llm_analysis = await get_llm_analysis_for_failed_response(
            {"manifest": manifest},
            "missing_agent_execution_url",
            protocol_version=protocol_version,
        )
        return {"valid": False, "reason": "Agent URL is required for fallback request", "events": None, "llm_analysis": llm_analysis}

    # Use the entire manifest request_body and POST it to the agent execution URL
    request_body = fallback.get("request_body")

    try:
        headers = build_auth_headers(auth, token) or {}
        # Ensure JSON content type
        if not any(k.lower() == "content-type" for k in headers.keys()):
            headers["Content-Type"] = "application/json"

        async with httpx.AsyncClient(timeout=60, follow_redirects=True, headers=headers) as httpx_client:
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
                protocol_version=protocol_version,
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
            {"error": str(exc)},
            "sdk_send_failed",
            protocol_version=protocol_version,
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


def validate_agent_card_with_sdk(
    card: Dict[str, Any],
    protocol_version: Optional[str] = None,
) -> tuple[bool, Optional[str]]:
    try:
        detected_version = protocol_version or detect_a2a_protocol_version(card)
        parse_agent_card_for_sdk(card, detected_version)
        return True, None
    except ImportError as exc:
        return False, f"Required A2A SDK compatibility module is unavailable: {str(exc)}"
    except Exception as exc:
        return False, str(exc)


def get_agent_execution_url_from_card(
    card: Dict[str, Any],
    protocol_version: Optional[str] = None,
) -> Optional[str]:
    detected_version = protocol_version or detect_a2a_protocol_version(card)
    if not detected_version:
        return None
    selected = get_selected_interface_details(card, detected_version)
    return selected.get("url")


def validate_agent_card_required_fields(
    card: Dict[str, Any],
    protocol_version: Optional[str] = None,
) -> list:
    errors = []
    protocol_version = protocol_version or detect_a2a_protocol_version(card)

    if protocol_version not in SUPPORTED_A2A_PROTOCOL_VERSIONS:
        return ["Unable to detect supported A2A protocol version from Agent Card"]

    for field in AGENT_CARD_REQUIRED_FIELDS:
        value = card.get(field)
        if value is None or value == "" or value == []:
            errors.append(f"Missing required AgentCard field: {field}")

    if not get_value(card, "defaultInputModes", "default_input_modes"):
        errors.append("Missing required AgentCard field: defaultInputModes/default_input_modes")
    if not get_value(card, "defaultOutputModes", "default_output_modes"):
        errors.append("Missing required AgentCard field: defaultOutputModes/default_output_modes")

    if protocol_version == "1.0":
        interfaces = get_value(card, "supportedInterfaces", "supported_interfaces")
        if not isinstance(interfaces, list) or not interfaces:
            errors.append("A2A v1 AgentCard.supportedInterfaces must be a non-empty list")
        else:
            has_supported_v1_interface = False
            for index, interface in enumerate(interfaces):
                if not isinstance(interface, dict):
                    errors.append(f"A2A v1 interface at index {index} must be an object")
                    continue

                url = interface.get("url")
                binding = get_value(interface, "protocolBinding", "protocol_binding")
                raw_version = get_value(interface, "protocolVersion", "protocol_version")
                version = normalize_protocol_version(raw_version)

                if not url:
                    errors.append(f"Missing A2A v1 interface URL at index {index}")
                if not binding:
                    errors.append(f"Missing A2A v1 protocolBinding at interface index {index}")
                if raw_version is None:
                    errors.append(f"Missing A2A v1 protocolVersion at interface index {index}")
                elif version != "1.0":
                    errors.append(
                        f"Unsupported A2A v1 protocolVersion at interface index {index}: {raw_version}"
                    )
                if url and binding and version == "1.0":
                    has_supported_v1_interface = True

            if not has_supported_v1_interface:
                errors.append("Agent Card does not advertise a usable A2A v1 interface")

    elif protocol_version == "0.3":
        top_level_version = get_value(card, "protocolVersion", "protocol_version")
        if top_level_version is not None and normalize_protocol_version(top_level_version) != "0.3":
            errors.append(f"Unsupported A2A v0.3 protocolVersion: {top_level_version}")
        if not card.get("url"):
            errors.append("Missing required A2A v0.3 AgentCard field: url")
        preferred_transport = get_value(card, "preferredTransport", "preferred_transport")
        if preferred_transport is not None and not str(preferred_transport).strip():
            errors.append("A2A v0.3 preferredTransport must not be empty")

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
    if hasattr(state, "name"):
        name = str(state.name)
        if name in TASK_STATE_MAP:
            return TASK_STATE_MAP[name]
    if hasattr(state, "value"):
        state = state.value
    value = str(state).strip()
    if "." in value:
        value = value.split(".")[-1]
    if value in TASK_STATE_MAP:
        return TASK_STATE_MAP[value]
    if value.upper() in TASK_STATE_MAP:
        return TASK_STATE_MAP[value.upper()]
    return TASK_STATE_MAP.get(value.replace("_", "-").lower())


def safe_model_dump(obj: Any) -> Any:
    if obj is None:
        return None
    if isinstance(obj, tuple):
        return [safe_model_dump(item) for item in obj if item is not None]
    if isinstance(obj, list):
        return [safe_model_dump(item) for item in obj if item is not None]
    if isinstance(obj, dict):
        return {key: safe_model_dump(value) for key, value in obj.items()}
    if hasattr(obj, "DESCRIPTOR"):
        try:
            from google.protobuf.json_format import MessageToDict
            return MessageToDict(
                obj,
                preserving_proto_field_name=False,
                use_integers_for_enums=False,
            )
        except Exception:
            pass
    if hasattr(obj, "model_dump"):
        return obj.model_dump(mode="json", by_alias=True, exclude_none=True)
    if hasattr(obj, "dict"):
        return obj.dict(by_alias=True, exclude_none=True)
    if isinstance(obj, (str, int, float, bool)):
        return obj
    return str(obj)


def extract_task_state_from_obj(obj: Any) -> Optional[str]:
    if not isinstance(obj, dict):
        return None
    task = obj.get("task")
    if isinstance(task, dict):
        status = task.get("status") or {}
        if isinstance(status, dict) and status.get("state"):
            return normalize_state(status.get("state"))
    status_update = obj.get("statusUpdate") or obj.get("status_update")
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

    candidates = []
    if isinstance(obj.get("message"), dict):
        candidates.append(obj["message"])
    result = obj.get("result")
    if isinstance(result, dict):
        if isinstance(result.get("message"), dict):
            candidates.append(result["message"])
        candidates.append(result)
    candidates.append(obj)

    for message in candidates:
        if not isinstance(message, dict):
            continue
        message_id = get_value(message, "messageId", "message_id")
        role = message.get("role")
        parts = message.get("parts")
        if message_id and role and isinstance(parts, list) and len(parts) > 0:
            return True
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


async def call_agent_v03_jsonrpc(
    agent_url: str,
    card: Dict[str, Any],
    auth: Optional[Dict[str, Any]],
    token: Optional[str],
) -> Dict[str, Any]:
    """Send a protocol-native v0.3 JSON-RPC validation request."""
    input_mode = choose_input_mode(card)
    message_text = get_validation_message_text(card)
    json_payload = build_json_validation_payload(card)

    if input_mode == "application/json":
        parts = [{"kind": "data", "data": json_payload}]
    else:
        parts = [{"kind": "text", "text": message_text}]

    request_body = {
        "jsonrpc": "2.0",
        "id": uuid.uuid4().hex,
        "method": "message/send",
        "params": {
            "message": {
                "role": "user",
                "messageId": uuid.uuid4().hex,
                "parts": parts,
            }
        },
    }

    headers = build_auth_headers(auth, token)
    headers.setdefault("Content-Type", "application/json")
    headers.setdefault("Accept", "application/json, text/event-stream")

    async with httpx.AsyncClient(
        headers=headers,
        timeout=60,
        follow_redirects=True,
    ) as client:
        response = await client.post(agent_url, json=request_body)
        response.raise_for_status()
        response_data = response.json()

    if not isinstance(response_data, dict):
        raise ValueError("A2A v0.3 agent returned a non-object JSON response")
    if response_data.get("jsonrpc") != "2.0":
        raise ValueError("A2A v0.3 response is missing jsonrpc=2.0")
    if response_data.get("id") is None:
        raise ValueError("A2A v0.3 response is missing id")
    if response_data.get("result") is None and response_data.get("error") is None:
        raise ValueError("A2A v0.3 response must contain result or error")
    if response_data.get("error") is not None:
        raise ValueError(f"A2A v0.3 JSON-RPC error: {response_data.get('error')}")

    return {
        "events": [response_data],
        "message_text": message_text,
        "json_payload": json_payload if input_mode == "application/json" else None,
        "protocol_version": "0.3",
        "protocol_binding": "JSONRPC",
        "selected_interface_url": agent_url,
        "compatibility_mode": "native-v0.3-jsonrpc",
    }


async def call_agent_with_a2a_sdk(
    base_url: str,
    card: Dict[str, Any],
    auth: Optional[Dict[str, Any]],
    token: Optional[str],
    protocol_version: str,
    selected_interface: Dict[str, Optional[str]],
    agent_card_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Run the message check selected from the already-fetched Agent Card version."""
    if protocol_version == "0.3":
        return await call_agent_v03_jsonrpc(
            agent_url=selected_interface.get("url") or base_url,
            card=card,
            auth=auth,
            token=token,
        )

    if protocol_version != "1.0":
        raise ValueError(f"Unsupported A2A protocol version: {protocol_version}")

    headers = build_auth_headers(auth, token)
    headers.setdefault("A2A-Version", "1.0")
    input_mode = choose_input_mode(card)
    message_text = get_validation_message_text(card)
    json_payload = build_json_validation_payload(card)

    sdk_card = parse_agent_card_for_sdk(card, protocol_version)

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
        ).create(sdk_card)

        message = build_core_message(
            input_mode=input_mode,
            message_text=message_text,
            json_payload=json_payload,
        )

        events = []
        try:
            from a2a.types import SendMessageRequest
            request = SendMessageRequest(message=message)
            async for chunk in client.send_message(request):
                dumped = safe_model_dump(chunk)
                if isinstance(dumped, list):
                    events.extend(dumped)
                else:
                    events.append(dumped)
        finally:
            try:
                await client.close()
            except Exception:
                pass

    return {
        "events": events,
        "message_text": message_text,
        "json_payload": json_payload if input_mode == "application/json" else None,
        "protocol_version": "1.0",
        "protocol_binding": selected_interface.get("binding"),
        "selected_interface_url": selected_interface.get("url"),
        "compatibility_mode": "native-v1",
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
        "protocol_version": agent_response.get("protocol_version"),
        "protocol_binding": agent_response.get("protocol_binding"),
        "selected_interface_url": agent_response.get("selected_interface_url"),
        "compatibility_mode": agent_response.get("compatibility_mode"),
    }


async def validate_a2a_agent_service(
    a2a_config: Optional[Dict[str, Any]],
    agent_name: Optional[str] = None,
    manifest_file: Optional[Any] = None,
) -> Dict[str, Any]:
    common_response_data = {
        "agentName": agent_name,
        "agentMode": "A2A",
        "validManifest": False,
        "validA2Aagent": False,
    }

    try:
        # initialized early so the outer except block can always reference it safely
        detected_protocol_version: Optional[str] = None

        a2a_config_provided = a2a_config is not None
        input_data: Dict[str, Any] = {}

        if a2a_config_provided:
            try:
                input_data = await parse_json_object(a2a_config, "a2aConfig")
            except Exception as exc:
                return response_obj(
                    400,
                    "Unable to parse a2aConfig JSON",
                    {
                        **common_response_data,
                        "field": "a2aConfig",
                        "error": str(exc),
                    },
                )

        deployment = input_data.get("deployment", {})
        agent_as_a2a = deployment.get("agentAsA2A", {})

        manifest_source = (
            manifest_file
            if manifest_file is not None
            else input_data.get("manifestFile")
        )

        try:
            manifest_data = await parse_json_object(manifest_source, "manifestFile")
        except Exception as exc:
            llm_analysis = await get_llm_analysis_for_failed_response(
                {"error": str(exc)},
                "invalid_manifest_json",
            )
            return response_obj(
                400,
                "Unable to parse manifestFile JSON",
                {
                    **common_response_data,
                    "field": "manifestFile",
                    "error": str(exc),
                    "llm_analysis": llm_analysis,
                },
            )

        if not agent_name:
            agent_name = get_agent_name_from_manifest(manifest_data)
        common_response_data["agentName"] = agent_name

        manifest_errors = validate_manifest_structure(manifest_data)
        if manifest_errors:
            return response_obj(
                400,
                "Manifest validation failed",
                {
                    **common_response_data,
                    "validManifest": False,
                    "validA2Aagent": False,
                    "errors": manifest_errors,
                },
            )

        common_response_data["validManifest"] = True
        server = agent_as_a2a.get("server", {})

        manifest_agent_url = build_manifest_url_from_manifest(manifest_data)
        if not manifest_agent_url:
            llm_analysis = await get_llm_analysis_for_failed_response(
                {"manifest": manifest_data},
                "invalid_manifest_invocation_url",
            )
            return response_obj(
                400,
                "Manifest invocation endpoint is missing or invalid",
                {**common_response_data, "validA2Aagent": False, "manifest_agent_url": manifest_agent_url, "llm_analysis": llm_analysis},
            )

        submitted_agent_url = manifest_agent_url

        auth = None
        token = None

        # Determine authentication strictly from DB auth record for the provided agent_name.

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
        if isinstance(db_pool, Exception) or hasattr(db_pool, "error"):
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

        if a2a_config_provided:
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

            agent_card_url = server.get("agent_card_path_url")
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
        else:
            agent_card_url = auth_record.get("agentcard_endpoint")
            if not agent_card_url:
                llm_analysis = await get_llm_analysis_for_failed_response(
                    {"agent_name": agent_name},
                    "missing_agent_card_path_url",
                )
                return response_obj(
                    400,
                    "Missing agentcard_endpoint in agent_authentication for this agent",
                    {**common_response_data, "field": "agent_authentication.agentcard_endpoint", "llm_analysis": llm_analysis},
                )

        agent_card_path = None
        if agent_card_url.startswith(manifest_agent_url):
            agent_card_path = agent_card_url[len(manifest_agent_url):]
            if not agent_card_path:
                agent_card_path = "/"
            elif not agent_card_path.startswith("/"):
                agent_card_path = "/" + agent_card_path
        else:
            # If the agent card URL is not under the manifest URL, fall back to the standard well-known path.
            agent_card_path = AGENT_CARD_WELL_KNOWN_PATH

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

        detected_protocol_version = detect_a2a_protocol_version(agent_card)
        if detected_protocol_version is None:
            llm_analysis = await get_llm_analysis_for_failed_response(
                {
                    "agent_card": scrub_sensitive_data(agent_card),
                    "supported_versions": sorted(SUPPORTED_A2A_PROTOCOL_VERSIONS),
                },
                "invalid_agent_card",
                protocol_version=detected_protocol_version,
            )
            return response_obj(
                400,
                "Unable to determine a supported A2A protocol version from Agent Card",
                {
                    **common_response_data,
                    "validManifest": True,
                    "validA2Aagent": False,
                    "agent_card_url": agent_card_url,
                    "supportedProtocolVersions": sorted(SUPPORTED_A2A_PROTOCOL_VERSIONS),
                    "llm_analysis": llm_analysis,
                },
            )

        selected_interface = get_selected_interface_details(
            agent_card,
            detected_protocol_version,
        )
        protocol_binding = selected_interface.get("binding")
        selected_interface_url = selected_interface.get("url")
        compatibility_mode = (
            "native-v1"
            if detected_protocol_version == "1.0"
            else "native-v0.3-jsonrpc"
        )

        sdk_valid, sdk_error = validate_agent_card_with_sdk(
            agent_card,
            detected_protocol_version,
        )
        if not sdk_valid:
            llm_analysis = await get_llm_analysis_for_failed_response(
                {"sdk_error": sdk_error},
                "invalid_agent_card",
                protocol_version=detected_protocol_version,
            )
            return response_obj(
                400,
                "Agent card failed A2A SDK validation",
                {**common_response_data, "validManifest": True, "validA2Aagent": False, "agent_card_url": agent_card_url, "error": sdk_error, "llm_analysis": llm_analysis},
            )

        required_field_errors = validate_agent_card_required_fields(
            agent_card, detected_protocol_version
        )
        if required_field_errors:
            llm_analysis = await get_llm_analysis_for_failed_response(
                {"missing_fields": required_field_errors},
                "missing_required_fields",
                protocol_version=detected_protocol_version,
            )
            return response_obj(
                400,
                "Agent card required field validation failed",
                {**common_response_data, "validManifest": True, "validA2Aagent": False, "errors": required_field_errors, "agent_card": agent_card, "llm_analysis": llm_analysis},
            )

        agent_url = selected_interface_url or get_agent_execution_url_from_card(agent_card, detected_protocol_version)
        if not agent_url:
            llm_analysis = await get_llm_analysis_for_failed_response(
                {"agent_card": agent_card},
                "missing_agent_execution_url",
                protocol_version=detected_protocol_version,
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
                protocol_version=detected_protocol_version,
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
                "detectedProtocolVersion": detected_protocol_version,
                "selectedProtocolBinding": protocol_binding,
                "selectedInterfaceUrl": selected_interface_url,
                "compatibilityMode": compatibility_mode,
                "agent_card_execution_url": agent_url,
            }

        manifest_health_result = await validate_manifest_health_checks(manifest_data, auth, token)
        if not manifest_health_result.get("valid", False):
            llm_analysis = await get_llm_analysis_for_failed_response(
                manifest_health_result,
                "health_check_failed",
                protocol_version=detected_protocol_version,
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
                base_url=agent_url,
                card=agent_card,
                auth=auth,
                token=token,
                protocol_version=detected_protocol_version,
                selected_interface=selected_interface,
                agent_card_path=agent_card_path,
            )
        except Exception as exc:
            if fallback_available:
                fallback_result = await call_agent_with_manifest_fallback(
                    manifest_data, auth, token, agent_url, agent_card_path,
                    protocol_version=detected_protocol_version,
                )
                if fallback_result.get("valid"):
                    return response_obj(
                        200,
                        "A2A agent validated successfully via manifest fallback",
                        {
                            **common_response_data,
                            "submitted_agent_url": submitted_agent_url,
                            "detectedProtocolVersion": detected_protocol_version,
                            "selectedProtocolBinding": protocol_binding,
                            "selectedInterfaceUrl": selected_interface_url,
                            "compatibilityMode": compatibility_mode,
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
                protocol_version=detected_protocol_version,
            )
            return response_obj(
                400,
                "A2A SDK failed to send validation message to agent",
                {
                    **common_response_data,
                    "submitted_agent_url": submitted_agent_url,
                    "detectedProtocolVersion": detected_protocol_version,
                    "selectedProtocolBinding": protocol_binding,
                    "selectedInterfaceUrl": selected_interface_url,
                    "compatibilityMode": compatibility_mode,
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
                fallback_result = await call_agent_with_manifest_fallback(
                    manifest_data, auth, token, agent_url, agent_card_path,
                    protocol_version=detected_protocol_version,
                )
                if fallback_result.get("valid"):
                    return response_obj(
                        200,
                        "A2A agent validated successfully via manifest fallback",
                        {
                            **common_response_data,
                            "submitted_agent_url": submitted_agent_url,
                            "detectedProtocolVersion": detected_protocol_version,
                            "selectedProtocolBinding": protocol_binding,
                            "selectedInterfaceUrl": selected_interface_url,
                            "compatibilityMode": compatibility_mode,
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

            llm_analysis = await get_llm_analysis_for_failed_response(
                agent_response,
                "invalid_task_state",
                protocol_version=detected_protocol_version,
            )

            return response_obj(
                422,
                "Agent responded, but response is not a valid task or message",
                {
                    **common_response_data,
                    "submitted_agent_url": submitted_agent_url,
                    "detectedProtocolVersion": detected_protocol_version,
                    "selectedProtocolBinding": protocol_binding,
                    "selectedInterfaceUrl": selected_interface_url,
                    "compatibilityMode": compatibility_mode,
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
                "validManifest": True,
                "validA2Aagent": True,
                "submitted_agent_url": submitted_agent_url,
                "detectedProtocolVersion": detected_protocol_version,
                "selectedProtocolBinding": protocol_binding,
                "selectedInterfaceUrl": selected_interface_url,
                "compatibilityMode": compatibility_mode,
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
        try:
            llm_analysis = await get_llm_analysis_for_failed_response(
                {"error": str(exc)},
                "unexpected_error",
                protocol_version=detected_protocol_version,
            )
        except Exception:
            llm_analysis = None

        return response_obj(
            500,
            "Unexpected validation error",
            {
                **common_response_data,
                "validA2Aagent": False,
                "error": str(exc),
                "llm_analysis": llm_analysis,
            },
        )
