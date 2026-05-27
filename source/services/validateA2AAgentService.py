import json
import uuid
from typing import Any, Dict, Optional

import httpx
from a2a.client import A2ACardResolver
from a2a.client.client import ClientConfig
from a2a.client.client_factory import ClientFactory
from a2a.types import DataPart, Message, TextPart
from a2a.utils.constants import AGENT_CARD_WELL_KNOWN_PATH
from connector.database.postgresConnector import get_db_pool
from services.agentAuthenticationServicegraphql import get_auth_by_agent_name
from services.mcpValidatorService import fetch_oauth_token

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
        "data": data or {},
    }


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
        return {"valid": False, "reason": "Manifest fallback request is not configured", "events": None}

    if not agent_url:
        return {"valid": False, "reason": "Agent URL is required for fallback request", "events": None}

    message = build_message_from_manifest_request_body(fallback["request_body"])
    if message is None:
        return {"valid": False, "reason": "Manifest request_body could not be converted to a Message", "events": None}

    try:
        async with httpx.AsyncClient(timeout=60, follow_redirects=True) as httpx_client:
            resolver = A2ACardResolver(
                httpx_client=httpx_client,
                base_url=agent_url.rstrip("/"),
                agent_card_path=agent_card_path or AGENT_CARD_WELL_KNOWN_PATH,
            )

            public_card = await resolver.get_agent_card()
            client = ClientFactory(
                config=ClientConfig(
                    streaming=False,
                    httpx_client=httpx_client,
                )
            ).create(public_card)

            events = []
            try:
                async for chunk in client.send_message(message):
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

        agent_response = {"events": events}
        task_state = extract_task_state(agent_response)
        is_valid_message = is_valid_a2a_message_response(agent_response)
        valid = task_state in VALID_TASK_STATES or is_valid_message

        return {
            "valid": valid,
            "url": agent_url,
            "method": "POST",
            "events": events,
            "task_state": task_state,
            "is_valid_message": is_valid_message,
            "reason": None if valid else "Fallback response did not satisfy A2A SDK response expectations",
        }
    except Exception as exc:
        return {
            "valid": False,
            "url": agent_url,
            "method": "POST",
            "events": None,
            "task_state": None,
            "is_valid_message": False,
            "reason": f"Fallback request failed: {str(exc)}",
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
        from a2a.types import AgentCard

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
    base_url: str,
    card: Dict[str, Any],
    auth: Optional[Dict[str, Any]],
    token: Optional[str],
    agent_card_path: Optional[str] = None,
) -> Dict[str, Any]:
    headers = build_auth_headers(auth, token)
    input_mode = choose_input_mode(card)
    message_text = get_validation_message_text(card)
    json_payload = build_json_validation_payload(card)

    resolver_agent_card_path = agent_card_path or AGENT_CARD_WELL_KNOWN_PATH

    async with httpx.AsyncClient(
        headers=headers,
        timeout=60,
        follow_redirects=True,
    ) as httpx_client:
        resolver = A2ACardResolver(
            httpx_client=httpx_client,
            base_url=base_url.rstrip("/"),
            agent_card_path=resolver_agent_card_path,
        )

        public_card = await resolver.get_agent_card()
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
) -> Dict[str, Any]:
    try:
        input_data = a2a_config if isinstance(a2a_config, dict) else json.loads(a2a_config)
        deployment = input_data.get("deployment", {})
        agent_as_a2a = deployment.get("agentAsA2A", {})

        manifest_data = manifest_file if manifest_file is not None else input_data.get("manifestFile")
        if manifest_data is None:
            return response_obj(
                400,
                "Manifest file is required for A2A validation",
                {"field": "manifestFile"},
            )

        if isinstance(manifest_data, str):
            try:
                manifest_data = json.loads(manifest_data)
            except Exception as exc:
                return response_obj(
                    400,
                    "Unable to parse manifestFile JSON",
                    {"error": str(exc)},
                )

        if not isinstance(manifest_data, dict):
            return response_obj(
                400,
                "manifestFile must be a JSON object",
                {"field": "manifestFile"},
            )

        if not agent_as_a2a.get("enabled", False):
            return response_obj(
                400,
                "A2A is not enabled in input JSON",
                {"field": "deployment.agentAsA2A.enabled"},
            )

        server = agent_as_a2a.get("server", {})
        base_url = server.get("base_url")
        agent_card_path = server.get("agent_card_path", "/.well-known/agent-card.json")

        if not base_url:
            return response_obj(400, "Missing server.base_url")

        submitted_agent_url = base_url
        agent_card_url = join_url(submitted_agent_url, agent_card_path)

        manifest_agent_url = build_manifest_url_from_manifest(manifest_data)
        if not manifest_agent_url:
            return response_obj(
                400,
                "Manifest invocation endpoint is missing or invalid",
                {"manifest_agent_url": manifest_agent_url},
            )

        auth = None
        token = None

        # Determine authentication strictly from DB auth record for the provided agent_name.

        if not agent_name:
            return response_obj(
                400,
                "agentName is required for A2A validation and auth lookup",
                {"field": "agentName"},
            )

        db_pool = await get_db_pool()
        if hasattr(db_pool, "error"):
            return response_obj(500, "Unable to connect to DB to fetch agent auth", {"error": getattr(db_pool, 'error', str(db_pool))})

        auth_record = await get_auth_by_agent_name(db_pool, agent_name)
        if not auth_record:
            return response_obj(
                404,
                "No auth configuration found for agent",
                {"agent_name": agent_name},
            )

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
                from services.mcpValidatorService import fetch_oauth_token
                token = await fetch_oauth_token(auth_record)
                auth = {
                    "type": "oauth2",
                    "client_id": auth_record.get("client_id"),
                    "client_secret": auth_record.get("client_secret"),
                    "token_endpoint": auth_record.get("token_endpoint"),
                    "scope": auth_record.get("client_scope"),
                }
            except Exception as exc:
                return response_obj(
                    500,
                    "Failed to fetch OAuth token for agent auth record",
                    {"error": str(exc)},
                )

        else:
            return response_obj(
                400,
                "Unsupported auth_type in agent auth record",
                {"auth_type": auth_type},
            )

        try:
            agent_card = await fetch_json(agent_card_url, auth, token)
        except Exception as exc:
            return response_obj(
                400,
                "Agent card endpoint is not accessible",
                {"agent_card_url": agent_card_url, "error": str(exc)},
            )

        sdk_valid, sdk_error = validate_agent_card_with_sdk(agent_card)
        if not sdk_valid:
            return response_obj(
                400,
                "Agent card failed A2A SDK validation",
                {"agent_card_url": agent_card_url, "error": sdk_error},
            )

        required_field_errors = validate_agent_card_required_fields(agent_card)
        if required_field_errors:
            return response_obj(
                400,
                "Agent card required field validation failed",
                {"errors": required_field_errors, "agent_card": agent_card},
            )

        agent_url = get_agent_execution_url_from_card(agent_card)
        if not agent_url:
            return response_obj(
                400,
                "Agent execution URL not found in Agent Card",
                {
                    "submitted_agent_url": submitted_agent_url,
                    "agent_card_url": agent_card_url,
                },
            )

        normalized_agent_url = normalize_url(agent_url)
        normalized_manifest_url = normalize_url(manifest_agent_url)
        if normalized_agent_url != normalized_manifest_url:
            return response_obj(
                422,
                "Agent Card execution URL does not match manifest invocation URL",
                {
                    "agent_card_execution_url": agent_url,
                    "agent_manifest_url": manifest_agent_url,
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
            return response_obj(
                422,
                "Agent manifest health checks failed",
                {
                    "agent_card_execution_url": agent_url,
                    "agent_manifest_url": manifest_agent_url,
                    "manifest_health_result": manifest_health_result,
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
                agent_card_path=agent_card_path,
            )
        except Exception as exc:
            if fallback_available:
                fallback_result = await call_agent_with_manifest_fallback(manifest_data, auth, token, agent_url, agent_card_path)
                if fallback_result.get("valid"):
                    return response_obj(
                        200,
                        "A2A agent validated successfully via manifest fallback",
                        {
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

            return response_obj(
                400,
                "A2A SDK failed to send validation message to agent",
                {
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
                },
            )

        task_state = extract_task_state(agent_response)
        is_valid_message = is_valid_a2a_message_response(agent_response)
        response_kind = get_response_kind(agent_response, task_state)
        agent_response_summary = build_agent_response_summary(agent_response, task_state)

        if task_state not in VALID_TASK_STATES and not is_valid_message:
            if fallback_available:
                fallback_result = await call_agent_with_manifest_fallback(manifest_data, auth, token, agent_url, agent_card_path)
                if fallback_result.get("valid"):
                    return response_obj(
                        200,
                        "A2A agent validated successfully via manifest fallback",
                        {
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

            return response_obj(
                422,
                "Agent responded, but response is not a valid task or message",
                {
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
                },
            )

        return response_obj(
            200,
            "A2A agent validated successfully",
            {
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
        return response_obj(500, "Unexpected validation error", {"error": str(exc)})
