import re
import httpx

from connector.database.postgresConnector import get_db_pool
from services.mcpOnlyValidatorService import validate_mcp_async
from services.mcpOnlyValidatorService import fetch_oauth_token
from services.logging.validatorLogger import validator_logger


def is_empty(value):
    if value is None:
        return True

    if isinstance(value, str) and not value.strip():
        return True

    if isinstance(value, list) and len(value) == 0:
        return True

    if isinstance(value, dict) and len(value) == 0:
        return True

    return False

def validate_manifest_for_mcp(manifest):
    errors = []
    warnings = []
    suggestions = []

    if not isinstance(manifest, dict):
        errors.append("Manifest must be a JSON object")
        suggestions.append("Upload a valid JSON object as the main manifest")
        return errors, warnings, suggestions

    contribution_type = manifest.get("contributionType")
    agent_name = manifest.get("stepName")

    deployment = manifest.get("deployment", {})
    service_endpoint = (
        deployment.get("service_endpoint", {})
        if isinstance(deployment, dict)
        else {}
    )
    invocation_endpoint = (
        deployment.get("invocation_endpoint", {})
        if isinstance(deployment, dict)
        else {}
    )

    base_url = service_endpoint.get("base_url")
    route = invocation_endpoint.get("route")

    if contribution_type != "Deployed":
        errors.append("contributionType must be 'Deployed'")
        suggestions.append("Set contributionType to 'Deployed'")

    if is_empty(agent_name):
        errors.append("stepName is required")
        suggestions.append("Provide a non-empty stepName")

    if not isinstance(deployment, dict) or is_empty(deployment):
        errors.append("deployment object is required")
        suggestions.append("Add deployment.service_endpoint and deployment.invocation_endpoint")

    if is_empty(base_url):
        errors.append("deployment.service_endpoint.base_url is required")
        suggestions.append("Provide base_url like https://example.com")

    elif not isinstance(base_url, str):
        errors.append("deployment.service_endpoint.base_url must be a string")

    else:
        cleaned_base_url = base_url.strip().rstrip("/")

        if not cleaned_base_url.startswith(("http://", "https://")):
            errors.append("base_url must start with http:// or https://")
            suggestions.append("Use a full URL like https://example.com")

        domain_part = (
            cleaned_base_url
            .replace("https://", "")
            .replace("http://", "")
        )

        if not domain_part:
            errors.append("base_url must contain a valid domain")
            suggestions.append("Provide a valid domain in base_url")

        elif "." not in domain_part:
            errors.append("base_url must contain a valid domain")
            suggestions.append("Example valid base_url: https://example.com")

        elif domain_part.startswith(".") or domain_part.endswith("."):
            errors.append("base_url domain is invalid")
            suggestions.append("Example valid base_url: https://example.com")

        if "/" in domain_part:
            warnings.append("base_url contains a path or route")
            suggestions.append(
                "Recommended: keep only the domain in base_url and move route/path into invocation_endpoint.route"
            )

    if is_empty(route):
        errors.append("deployment.invocation_endpoint.route is required")
        suggestions.append("Provide route like /mcp, /api/mcp, or any valid API path")

    elif not isinstance(route, str):
        errors.append("deployment.invocation_endpoint.route must be a string")

    else:
        cleaned_route = route.strip()

        if not cleaned_route.startswith("/"):
            errors.append("route must start with /")
            suggestions.append("Example valid routes: /mcp, /api/mcp, /agent/invoke")

    return errors, warnings, suggestions

def validate_mcp_config(mcp_config):
    errors = []
    warnings = []
    suggestions = []

    if not isinstance(mcp_config, dict):
        errors.append("mcpManifestFile must contain a JSON object")
        suggestions.append("Upload a valid MCP manifest JSON object")
        return errors, warnings, suggestions

    deployment = mcp_config.get("deployment", {})
    agent_mcp = deployment.get("agentAsMCP", {}) if isinstance(deployment, dict) else {}

    if not isinstance(deployment, dict) or is_empty(deployment):
        errors.append("mcpManifestFile.deployment is required")
        suggestions.append("Add deployment.agentAsMCP configuration")

    if not isinstance(agent_mcp, dict) or is_empty(agent_mcp):
        errors.append("deployment.agentAsMCP is required")
        suggestions.append("Add deployment.agentAsMCP.enabled = true")

    else:
        enabled_value = agent_mcp.get("enabled")
        normalized_enabled = None

        if isinstance(enabled_value, bool):
            normalized_enabled = enabled_value

        elif isinstance(enabled_value, str):
            value = enabled_value.strip().lower()

            if value == "true":
                normalized_enabled = True
            elif value == "false":
                normalized_enabled = False

        if normalized_enabled is None:
            errors.append(
                "deployment.agentAsMCP.enabled must be a valid boolean value: true or false"
            )
            suggestions.append(
                "Use true/false as boolean or string, for example true, false, \"true\", or \"false\""
            )

        elif normalized_enabled is False:
            errors.append("deployment.agentAsMCP.enabled must be true")
            suggestions.append("Set deployment.agentAsMCP.enabled to true")

    return errors, warnings, suggestions


def validate_input_parameters(manifest, request_body):
    try:
        input_params = (
            manifest.get("input_output", {})
            .get("input", {})
            .get("input_parameters", {})
        )

        required_params = input_params.get("required", [])
        missing = []

        for param in required_params:
            name = param.get("name")

            if not name:
                continue

            if name not in request_body or request_body[name] in [None, ""]:
                missing.append(name)

        return missing

    except Exception:
        return []


def extract_chat(chat_test_result, fallback_status=None, fallback_response=None):
    if not isinstance(chat_test_result, dict):
        return fallback_status, fallback_response

    if chat_test_result.get("status") == "success":
        return (
            chat_test_result.get("http_status"),
            chat_test_result.get("response"),
        )

    return fallback_status, fallback_response


async def build_chat_auth_headers(agent_name, db_pool):
    headers = {}

    try:
        from services.agentAuthenticationServicegraphql import get_auth_by_agent_name

        auth_record = await get_auth_by_agent_name(db_pool, agent_name)

        if not auth_record:
            return headers

        auth_type = auth_record.get("auth_type", "").lower()

        if auth_type in ["jwt", "bearer"]:
            token = auth_record.get("token")

            if token:
                headers["Authorization"] = f"Bearer {token}"

        elif auth_type == "api_key":
            token = auth_record.get("token")
            header_name = auth_record.get("header_name", "x-api-key")

            if token:
                headers[header_name] = token

        elif auth_type == "oauth":
            access_token = await fetch_oauth_token(auth_record)

            if access_token:
                headers["Authorization"] = f"Bearer {access_token}"

    except Exception as e:
        print(f"[DEBUG MCP CHAT] Auth header build failed: {str(e)}")

    return headers


async def execute_chat_test(manifest, base_url, db_pool):
    try:
        input_output = manifest.get("input_output", {})

        chat_test = (
            input_output.get("input", {})
            .get("input_prompt", {})
            .get("chat_test")
        )

        if not chat_test:
            return {
                "status": "skipped",
                "message": "No chat_test found in manifest"
            }

        endpoint = chat_test.get("endpoint")
        method = chat_test.get("method", "POST").upper()
        request_body = chat_test.get("request_body", {})

        if not endpoint:
            return {
                "status": "error",
                "message": "chat_test.endpoint is missing"
            }

        if not isinstance(request_body, dict):
            return {
                "status": "error",
                "message": "chat_test.request_body must be an object"
            }

        missing_params = validate_input_parameters(manifest, request_body)

        if missing_params:
            return {
                "status": "error",
                "message": f"Missing required input parameters: {missing_params}"
            }

        if endpoint.startswith("http"):
            test_url = endpoint

        elif base_url.rstrip("/").endswith(endpoint):
            test_url = base_url.rstrip("/")

        else:
            test_url = f"{base_url.rstrip('/')}{endpoint}"

        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream"
        }

        agent_name = manifest.get("stepName")
        auth_headers = await build_chat_auth_headers(agent_name, db_pool)

        headers.update(auth_headers)

        async with httpx.AsyncClient(
            timeout=30,
            verify=False,
            follow_redirects=False
        ) as client:

            if method == "POST":
                response = await client.post(
                    test_url,
                    json=request_body,
                    headers=headers
                )

            elif method == "GET":
                response = await client.get(
                    test_url,
                    params=request_body,
                    headers=headers
                )

            elif method == "PUT":
                response = await client.put(
                    test_url,
                    json=request_body,
                    headers=headers
                )

            else:
                return {
                    "status": "error",
                    "message": f"Unsupported chat_test method: {method}"
                }

        try:
            response_data = response.json()
        except Exception:
            response_data = response.text

        return {
            "status": "success" if 200 <= response.status_code < 400 else "error",
            "http_status": response.status_code,
            "response": response_data,
            "protocol": "rest"
        }

    except httpx.TimeoutException:
        return {
            "status": "error",
            "message": "Chat test request timed out"
        }

    except httpx.ConnectError:
        return {
            "status": "error",
            "message": "Chat test endpoint is not reachable"
        }

    except Exception as e:
        return {
            "status": "error",
            "message": f"Chat test failed: {str(e)}"
        }


async def validate_mcp_agent_service(manifest, mcp_config):
    errors = []
    warnings = []
    suggestions = []

    agent_name = manifest.get("stepName") if isinstance(manifest, dict) else None
    validator_logger.info(f"Starting MCP agent validation, agent_name={agent_name}")

    manifest_errors, manifest_warnings, manifest_suggestions = validate_manifest_for_mcp(manifest)
    mcp_errors, mcp_warnings, mcp_suggestions = validate_mcp_config(mcp_config)

    errors.extend(manifest_errors)
    warnings.extend(manifest_warnings)
    suggestions.extend(manifest_suggestions)

    if manifest_errors:
        validator_logger.warning(f"Manifest validation: errors={len(manifest_errors)}, warnings={len(manifest_warnings)}")
    else:
        validator_logger.info(f"Manifest validation: errors={len(manifest_errors)}, warnings={len(manifest_warnings)}")

    errors.extend(mcp_errors)
    warnings.extend(mcp_warnings)
    suggestions.extend(mcp_suggestions)

    if mcp_errors:
        validator_logger.warning(f"MCP config validation: errors={len(mcp_errors)}, warnings={len(mcp_warnings)}")
    else:
        validator_logger.info(f"MCP config validation: errors={len(mcp_errors)}, warnings={len(mcp_warnings)}")

    deployment = manifest.get("deployment", {}) if isinstance(manifest, dict) else {}
    service_endpoint = deployment.get("service_endpoint", {}) if isinstance(deployment, dict) else {}
    invocation_endpoint = deployment.get("invocation_endpoint", {}) if isinstance(deployment, dict) else {}

    base_url = service_endpoint.get("base_url")
    route = invocation_endpoint.get("route")
    agent_name = manifest.get("stepName") if isinstance(manifest, dict) else None

    runtime_context = None
    mcp_details = None
    chat_status = None
    chat_response = None

    if errors:
        validator_logger.warning(f"Validation aborted: {len(errors)} errors before live checks")
        return {
            "valid_manifest": False,
            "valid_mcp": False,
            "errors": errors,
            "warnings": warnings,
            "suggestions": suggestions,
            "agent_name": agent_name,
            "agent_mode": "MCP",
            "chat_status": None,
            "chat_response": None,
            "runtime_context": None,
            "mcp_details": None,
        }

    route = route.strip()

    if not route.startswith("/"):
        route = "/" + route

    runtime_context = {
        "base_url": base_url,
        "route": route,
        "full_url": f"{base_url.rstrip('/')}{route}",
        "agent_name": agent_name,
    }

    try:
        validator_logger.debug("Acquiring DB connection pool")
        pool = await get_db_pool()

    except Exception as e:
        validator_logger.error(f"DB connection failed: {str(e)}")
        return {
            "valid_manifest": True,
            "valid_mcp": False,
            "errors": [f"Database connection failed: {str(e)}"],
            "warnings": warnings,
            "suggestions": [
                "Check database connectivity because auth lookup requires DB access."
            ],
            "agent_name": agent_name,
            "agent_mode": "MCP",
            "chat_status": None,
            "chat_response": None,
            "runtime_context": runtime_context,
            "mcp_details": None,
        }

    full_url = runtime_context.get("full_url")
    validator_logger.info(f"Running MCP async validation against {full_url}")

    mcp_result = await validate_mcp_async(
        mcp_config=mcp_config,
        runtime_context=runtime_context,
        db_pool=pool
    )

    validator_logger.info(
        f"MCP async validation complete: valid={mcp_result.get('valid_mcp')}, "
        f"tools={mcp_result.get('tool_count', 0)}"
    )

    errors.extend(mcp_result.get("errors") or [])
    warnings.extend(mcp_result.get("warnings") or [])
    suggestions.extend(mcp_result.get("suggestions") or [])

    mcp_details = {
        "endpoint": mcp_result.get("mcp_endpoint"),
        "tool_count": mcp_result.get("tool_count"),
        "tools": mcp_result.get("tools"),
        "tool_call_validated": mcp_result.get("tool_call_validated"),
        "tool_business_validated": mcp_result.get("tool_business_validated"),
        "tool_call_results": mcp_result.get("tool_call_results"),
        "capability_prompt_test": mcp_result.get("capability_prompt_test"),
        "mcp_strategy_used": mcp_result.get("mcp_strategy_used"),
        "mcp_strategy_attempts": mcp_result.get("mcp_strategy_attempts"),
        "runtime_type_analysis": mcp_result.get("runtime_type_analysis"),
    }

    validator_logger.info(f"Executing chat test, agent_name={agent_name}")
    chat_test = await execute_chat_test(
        manifest=manifest,
        base_url=base_url,
        db_pool=pool
    )

    chat_test_status = chat_test.get("status")
    if chat_test_status == "error":
        validator_logger.warning(f"Chat test result: status={chat_test_status}")
    elif chat_test_status != "skipped":
        validator_logger.info(f"Chat test result: status={chat_test_status}")

    if chat_test.get("status") != "skipped":
        mcp_details["chat_test"] = chat_test

    if chat_test.get("status") == "error":
        warnings.append(
            f"Chat test issue: {chat_test.get('message', 'Unknown error')}"
        )

    chat_status, chat_response = extract_chat(chat_test)

    valid_mcp = bool(mcp_result.get("valid_mcp")) and not errors
    validator_logger.info(
        f"validate_mcp_agent_service complete: valid_manifest=True, "
        f"valid_mcp={valid_mcp}, errors={len(errors)}"
    )

    return {
        "valid_manifest": True,
        "valid_mcp": valid_mcp,
        "errors": errors,
        "warnings": warnings,
        "suggestions": suggestions,
        "agent_name": agent_name,
        "agent_mode": "MCP",
        "chat_status": str(chat_status) if chat_status else None,
        "chat_response": chat_response,
        "runtime_context": runtime_context,
        "mcp_details": mcp_details,
    }
