import httpx

from connector.database.postgresConnector import get_db_pool
from services.mcpOnlyValidatorService import (
    fetch_oauth_token,
    validate_mcp_async,
)


PLACEHOLDER_VALUES = {
    "",
    "na",
    "n/a",
    "none",
    "null",
    "undefined",
}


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


def normalize_manifest_value(value, default=None):
    """
    Normalize empty and placeholder manifest values.

    Values such as "", "NA", "N/A", "none", and "null" are treated
    as unavailable.
    """
    if value is None:
        return default

    if isinstance(value, str):
        normalized_value = value.strip()

        if normalized_value.lower() in PLACEHOLDER_VALUES:
            return default

        return normalized_value

    return value


def normalize_positive_timeout(value, default):
    """
    Return a positive timeout value or the supplied default.
    """
    if isinstance(value, bool):
        return default

    if isinstance(value, (int, float)) and value > 0:
        return value

    if isinstance(value, str):
        try:
            parsed_value = float(value.strip())

            if parsed_value > 0:
                return parsed_value

        except (TypeError, ValueError):
            pass

    return default


def validate_manifest_for_mcp(manifest):
    errors = []
    warnings = []
    suggestions = []

    if not isinstance(manifest, dict):
        errors.append("Manifest must be a JSON object")
        suggestions.append(
            "Upload a valid JSON object as the main manifest"
        )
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
        suggestions.append(
            "Set contributionType to 'Deployed'"
        )

    if is_empty(agent_name):
        errors.append("stepName is required")
        suggestions.append(
            "Provide a non-empty stepName"
        )

    if not isinstance(deployment, dict) or is_empty(deployment):
        errors.append("deployment object is required")
        suggestions.append(
            "Add deployment.service_endpoint and "
            "deployment.invocation_endpoint"
        )

    if is_empty(base_url):
        errors.append(
            "deployment.service_endpoint.base_url is required"
        )
        suggestions.append(
            "Provide base_url like https://example.com"
        )

    elif not isinstance(base_url, str):
        errors.append(
            "deployment.service_endpoint.base_url must be a string"
        )

    else:
        cleaned_base_url = base_url.strip().rstrip("/")

        if not cleaned_base_url.startswith(("http://", "https://")):
            errors.append(
                "base_url must start with http:// or https://"
            )
            suggestions.append(
                "Use a full URL like https://example.com"
            )

        domain_part = (
            cleaned_base_url
            .replace("https://", "")
            .replace("http://", "")
        )

        if not domain_part:
            errors.append(
                "base_url must contain a valid domain"
            )
            suggestions.append(
                "Provide a valid domain in base_url"
            )

        elif "." not in domain_part:
            errors.append(
                "base_url must contain a valid domain"
            )
            suggestions.append(
                "Example valid base_url: https://example.com"
            )

        elif (
            domain_part.startswith(".")
            or domain_part.endswith(".")
        ):
            errors.append(
                "base_url domain is invalid"
            )
            suggestions.append(
                "Example valid base_url: https://example.com"
            )

        if "/" in domain_part:
            warnings.append(
                "base_url contains a path or route"
            )
            suggestions.append(
                "Recommended: keep only the domain in base_url "
                "and move route/path into "
                "invocation_endpoint.route"
            )

    if is_empty(route):
        errors.append(
            "deployment.invocation_endpoint.route is required"
        )
        suggestions.append(
            "Provide route like /mcp, /api/mcp, "
            "or any valid API path"
        )

    elif not isinstance(route, str):
        errors.append(
            "deployment.invocation_endpoint.route "
            "must be a string"
        )

    else:
        cleaned_route = route.strip()

        if not cleaned_route.startswith("/"):
            errors.append(
                "route must start with /"
            )
            suggestions.append(
                "Example valid routes: "
                "/mcp, /api/mcp, /agent/invoke"
            )

    return errors, warnings, suggestions


def validate_mcp_config(mcp_config):
    """
    Validate the optional legacy MCP manifest.

    The second manifest is no longer required. This validation runs
    only when the caller supplies mcpManifestFile.
    """
    errors = []
    warnings = []
    suggestions = []

    if mcp_config is None:
        return errors, warnings, suggestions

    if not isinstance(mcp_config, dict):
        errors.append(
            "mcpManifestFile must contain a JSON object"
        )
        suggestions.append(
            "Upload a valid MCP manifest JSON object"
        )
        return errors, warnings, suggestions

    deployment = mcp_config.get("deployment", {})

    agent_mcp = (
        deployment.get("agentAsMCP", {})
        if isinstance(deployment, dict)
        else {}
    )

    if (
        not isinstance(deployment, dict)
        or is_empty(deployment)
    ):
        warnings.append(
            "Optional mcpManifestFile.deployment is empty"
        )

    if (
        not isinstance(agent_mcp, dict)
        or is_empty(agent_mcp)
    ):
        warnings.append(
            "Optional deployment.agentAsMCP configuration "
            "is empty"
        )

    return errors, warnings, suggestions


def get_manifest_authentication_config(manifest):
    """
    Read authentication configuration from:

    deployment.hasUI.config.authentication

    deployment.hasUI.enabled is intentionally ignored because it only
    identifies whether the deployed asset has a UI.
    """
    if not isinstance(manifest, dict):
        return {}

    deployment = manifest.get("deployment", {})

    if not isinstance(deployment, dict):
        return {}

    has_ui = deployment.get("hasUI", {})

    if not isinstance(has_ui, dict):
        return {}

    ui_config = has_ui.get("config", {})

    if not isinstance(ui_config, dict):
        return {}

    authentication = ui_config.get("authentication", {})

    if not isinstance(authentication, dict):
        return {}

    auth_type = normalize_manifest_value(
        authentication.get("type")
    )

    header_name = normalize_manifest_value(
        authentication.get("headerName")
    )

    prefix = normalize_manifest_value(
        authentication.get("prefix"),
        default="Bearer"
    )

    token_endpoint = normalize_manifest_value(
        authentication.get("tokenEndpoint")
    )

    required_value = normalize_manifest_value(
        authentication.get("required")
    )

    alternative_schemes = authentication.get(
        "alternativeSchemes",
        []
    )

    if not isinstance(alternative_schemes, list):
        alternative_schemes = []

    return {
        "enabled": auth_type is not None,
        "type": (
            auth_type.lower()
            if isinstance(auth_type, str)
            else auth_type
        ),
        "header_name": header_name,
        "prefix": prefix,
        "token_endpoint": token_endpoint,
        "required": required_value,
        "alternative_schemes": alternative_schemes,
    }


def build_mcp_config_from_manifest(
    manifest,
    runtime_context
):
    """
    Build the MCP runtime configuration entirely from the first
    manifest.

    The optional second manifest is not required for this configuration.
    """
    deployment = (
        manifest.get("deployment", {})
        if isinstance(manifest, dict)
        else {}
    )

    service_endpoint = (
        deployment.get("service_endpoint", {})
        if isinstance(deployment, dict)
        else {}
    )

    timeout_config = (
        service_endpoint.get("timeout", {})
        if isinstance(service_endpoint, dict)
        else {}
    )

    if not isinstance(timeout_config, dict):
        timeout_config = {}

    connect_timeout = normalize_positive_timeout(
        timeout_config.get("connect_seconds"),
        default=5
    )

    read_timeout = normalize_positive_timeout(
        timeout_config.get("read_seconds"),
        default=30
    )

    authentication = get_manifest_authentication_config(
        manifest
    )

    return {
        "deployment": {
            "agentAsMCP": {
                "enabled": True,
                "server": {
                    "url": runtime_context.get("full_url"),
                    "authentication": authentication,
                    "timeout": {
                        "connect_seconds": connect_timeout,
                        "read_seconds": read_timeout,
                    },
                },
            }
        }
    }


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

            if (
                name not in request_body
                or request_body[name] in [None, ""]
            ):
                missing.append(name)

        return missing

    except Exception:
        return []


def extract_chat(
    chat_test_result,
    fallback_status=None,
    fallback_response=None
):
    if not isinstance(chat_test_result, dict):
        return fallback_status, fallback_response

    if chat_test_result.get("status") == "success":
        return (
            chat_test_result.get("http_status"),
            chat_test_result.get("response"),
        )

    return fallback_status, fallback_response


async def build_chat_auth_headers(
    agent_name,
    db_pool,
    manifest=None
):
    headers = {}

    try:
        from services.agentAuthenticationServicegraphql import (
            get_auth_by_agent_name,
        )

        auth_record = await get_auth_by_agent_name(
            db_pool,
            agent_name
        )

        if not auth_record:
            return headers

        manifest_auth = get_manifest_authentication_config(
            manifest
        )

        auth_type = (
            manifest_auth.get("type")
            or auth_record.get("auth_type", "")
        )

        auth_type = (
            auth_type.strip().lower()
            if isinstance(auth_type, str)
            else ""
        )

        header_name = (
            manifest_auth.get("header_name")
            or auth_record.get("header_name")
        )

        prefix = (
            manifest_auth.get("prefix")
            or "Bearer"
        )

        if auth_type in ["jwt", "bearer"]:
            token = auth_record.get("token")

            if token:
                resolved_header_name = (
                    header_name
                    or "Authorization"
                )

                if (
                    resolved_header_name.lower()
                    == "authorization"
                ):
                    headers[resolved_header_name] = (
                        f"{prefix} {token}".strip()
                    )
                else:
                    headers[resolved_header_name] = token

        elif auth_type == "api_key":
            token = auth_record.get("token")

            resolved_header_name = (
                header_name
                or "x-api-key"
            )

            if token:
                headers[resolved_header_name] = token

        elif auth_type == "oauth":
            auth_record_for_oauth = dict(auth_record)

            if (
                not auth_record_for_oauth.get(
                    "token_endpoint"
                )
                and manifest_auth.get("token_endpoint")
            ):
                auth_record_for_oauth["token_endpoint"] = (
                    manifest_auth.get("token_endpoint")
                )

            access_token = await fetch_oauth_token(
                auth_record_for_oauth
            )

            if access_token:
                resolved_header_name = (
                    header_name
                    or "Authorization"
                )

                headers[resolved_header_name] = (
                    f"{prefix} {access_token}".strip()
                )

    except Exception as e:
        print(
            "[DEBUG MCP CHAT] "
            f"Auth header build failed: {str(e)}"
        )

    return headers


async def execute_chat_test(
    manifest,
    base_url,
    db_pool
):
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
                "message": (
                    "No chat_test found in manifest"
                ),
            }

        endpoint = chat_test.get("endpoint")
        method = chat_test.get(
            "method",
            "POST"
        ).upper()

        request_body = chat_test.get(
            "request_body",
            {}
        )

        if not endpoint:
            return {
                "status": "error",
                "message": (
                    "chat_test.endpoint is missing"
                ),
            }

        if not isinstance(request_body, dict):
            return {
                "status": "error",
                "message": (
                    "chat_test.request_body "
                    "must be an object"
                ),
            }

        missing_params = validate_input_parameters(
            manifest,
            request_body
        )

        if missing_params:
            return {
                "status": "error",
                "message": (
                    "Missing required input parameters: "
                    f"{missing_params}"
                ),
            }

        if endpoint.startswith("http"):
            test_url = endpoint

        elif base_url.rstrip("/").endswith(endpoint):
            test_url = base_url.rstrip("/")

        else:
            test_url = (
                f"{base_url.rstrip('/')}{endpoint}"
            )

        headers = {
            "Content-Type": "application/json",
            "Accept": (
                "application/json, text/event-stream"
            ),
        }

        agent_name = manifest.get("stepName")

        auth_headers = await build_chat_auth_headers(
            agent_name=agent_name,
            db_pool=db_pool,
            manifest=manifest
        )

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
                    "message": (
                        "Unsupported chat_test method: "
                        f"{method}"
                    ),
                }

        try:
            response_data = response.json()

        except Exception:
            response_data = response.text

        return {
            "status": (
                "success"
                if 200 <= response.status_code < 400
                else "error"
            ),
            "http_status": response.status_code,
            "response": response_data,
            "protocol": "rest",
        }

    except httpx.TimeoutException:
        return {
            "status": "error",
            "message": (
                "Chat test request timed out"
            ),
        }

    except httpx.ConnectError:
        return {
            "status": "error",
            "message": (
                "Chat test endpoint is not reachable"
            ),
        }

    except Exception as e:
        return {
            "status": "error",
            "message": (
                f"Chat test failed: {str(e)}"
            ),
        }


async def validate_mcp_agent_service(
    manifest,
    mcp_config=None
):
    errors = []
    warnings = []
    suggestions = []

    (
        manifest_errors,
        manifest_warnings,
        manifest_suggestions,
    ) = validate_manifest_for_mcp(manifest)

    (
        mcp_errors,
        mcp_warnings,
        mcp_suggestions,
    ) = validate_mcp_config(mcp_config)

    errors.extend(manifest_errors)
    warnings.extend(manifest_warnings)
    suggestions.extend(manifest_suggestions)

    errors.extend(mcp_errors)
    warnings.extend(mcp_warnings)
    suggestions.extend(mcp_suggestions)

    deployment = (
        manifest.get("deployment", {})
        if isinstance(manifest, dict)
        else {}
    )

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

    agent_name = (
        manifest.get("stepName")
        if isinstance(manifest, dict)
        else None
    )

    runtime_context = None
    mcp_details = None
    chat_status = None
    chat_response = None

    if errors:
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

    base_url = base_url.strip().rstrip("/")
    route = route.strip()

    if not route.startswith("/"):
        route = "/" + route

    runtime_context = {
        "base_url": base_url,
        "route": route,
        "full_url": f"{base_url}{route}",
        "agent_name": agent_name,
    }

    derived_mcp_config = build_mcp_config_from_manifest(
        manifest=manifest,
        runtime_context=runtime_context
    )

    try:
        pool = await get_db_pool()

    except Exception as e:
        return {
            "valid_manifest": True,
            "valid_mcp": False,
            "errors": [
                f"Database connection failed: {str(e)}"
            ],
            "warnings": warnings,
            "suggestions": [
                (
                    "Check database connectivity because "
                    "authentication lookup requires DB access."
                )
            ],
            "agent_name": agent_name,
            "agent_mode": "MCP",
            "chat_status": None,
            "chat_response": None,
            "runtime_context": runtime_context,
            "mcp_details": None,
        }

    mcp_result = await validate_mcp_async(
        mcp_config=derived_mcp_config,
        runtime_context=runtime_context,
        db_pool=pool
    )

    errors.extend(
        mcp_result.get("errors") or []
    )

    warnings.extend(
        mcp_result.get("warnings") or []
    )

    suggestions.extend(
        mcp_result.get("suggestions") or []
    )

    mcp_details = {
        "endpoint": mcp_result.get(
            "mcp_endpoint"
        ),
        "tool_count": mcp_result.get(
            "tool_count"
        ),
        "tools": mcp_result.get(
            "tools"
        ),
        "tool_call_validated": mcp_result.get(
            "tool_call_validated"
        ),
        "tool_business_validated": mcp_result.get(
            "tool_business_validated"
        ),
        "tool_call_results": mcp_result.get(
            "tool_call_results"
        ),
        "capability_prompt_test": mcp_result.get(
            "capability_prompt_test"
        ),
        "mcp_strategy_used": mcp_result.get(
            "mcp_strategy_used"
        ),
        "mcp_strategy_attempts": mcp_result.get(
            "mcp_strategy_attempts"
        ),
        "runtime_type_analysis": mcp_result.get(
            "runtime_type_analysis"
        ),
        "configuration_source": "manifestFile",
    }

    chat_test = await execute_chat_test(
        manifest=manifest,
        base_url=base_url,
        db_pool=pool
    )

    if chat_test.get("status") != "skipped":
        mcp_details["chat_test"] = chat_test

    if chat_test.get("status") == "error":
        warnings.append(
            "Chat test issue: "
            f"{chat_test.get('message', 'Unknown error')}"
        )

    chat_status, chat_response = extract_chat(
        chat_test
    )

    return {
        "valid_manifest": True,
        "valid_mcp": (
            bool(mcp_result.get("valid_mcp"))
            and not errors
        ),
        "errors": errors,
        "warnings": warnings,
        "suggestions": suggestions,
        "agent_name": agent_name,
        "agent_mode": "MCP",
        "chat_status": (
            str(chat_status)
            if chat_status is not None
            else None
        ),
        "chat_response": chat_response,
        "runtime_context": runtime_context,
        "mcp_details": mcp_details,
    }
