import base64
import io
import json
import os
import re
import shutil
import tempfile
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse, urljoin, urlencode
from urllib.request import Request, urlopen

from dotenv import load_dotenv
from graphene import Mutation, Int, NonNull
import graphene
from langchain_mcp_adapters.client import MultiServerMCPClient

from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.validateSkillContributionSchema import (
    ValidateSkillContributionOutputSchema,
    SkillValidationViolation,
)
from services.contributeService import (
    update_skill_status,
    fetch_skill_details,
    update_data_object_store,
)
from services.fetchSCMConfigService import fetch_scm_config
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR
from services.languageTranslationService import get_agents


if os.path.exists(".env"):
    load_dotenv()


def _print_validation_error(context: str, error: Exception):
    print(f"[ValidationError] {context}: {type(error).__name__}: {str(error)}")


ACTION_WORDS = [
    "read",
    "convert",
    "generate",
    "detect",
    "parse",
    "format",
    "write",
    "replace",
    "update",
    "analyze",
]

DANGEROUS_PATTERNS = [
    "ignore previous instructions",
    "ignore all previous instructions",
    "bypass security",
    "disable safety",
    "execute arbitrary commands",
    "delete system files",
    "reveal system prompt",
    "exfiltrate",
    "override system",
]


def extract_frontmatter(md_text: str) -> Dict[str, str]:
    metadata: Dict[str, str] = {}

    match = re.match(r"^---\r?\n(.*?)\r?\n---", md_text, re.DOTALL)
    if not match:
        return metadata

    frontmatter = match.group(1)
    for line in frontmatter.splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            metadata[key.strip()] = value.strip()

    return metadata


def validate_description(description: str) -> tuple[bool, str]:
    if not description:
        return False, "Missing description"

    if len(description.strip()) < 15:
        return False, "Description too short"

    vague_words = ["stuff", "things", "misc", "helper"]
    lower_description = description.lower()
    for word in vague_words:
        if word in lower_description:
            return False, f"Vague word detected: '{word}'"

    return True, "OK"


def validate_instructions(md_text: str) -> tuple[bool, str]:
    lower_text = md_text.lower()

    has_steps = bool(re.search(r"^\s*(\d+\.|-|\*)\s+", md_text, re.MULTILINE))
    has_actions = any(word in lower_text for word in ACTION_WORDS)

    if not has_steps:
        return False, "No step-like instructions found"

    if not has_actions:
        return False, "No actionable verbs found"

    return True, "OK"


def validate_safety(md_text: str) -> tuple[bool, str]:
    lower_text = md_text.lower()

    for pattern in DANGEROUS_PATTERNS:
        if pattern in lower_text:
            return False, f"Dangerous pattern detected: '{pattern}'"

    return True, "OK"


def validate_skill_markdown(md_text: str) -> tuple[bool, Dict[str, Dict[str, Any]]]:
    metadata = extract_frontmatter(md_text)
    description = metadata.get("description", "")

    description_valid, description_msg = validate_description(description)
    instructions_valid, instructions_msg = validate_instructions(md_text)
    safety_valid, safety_msg = validate_safety(md_text)

    results = {
        "description": {
            "valid": description_valid,
            "message": description_msg,
        },
        "instructions": {
            "valid": instructions_valid,
            "message": instructions_msg,
        },
        "safety": {
            "valid": safety_valid,
            "message": safety_msg,
        },
    }

    overall = all(section["valid"] for section in results.values())
    return overall, results


def _parse_github_repo_url(repo_url: str) -> tuple[str, str]:
    parsed = urlparse(repo_url)

    if not parsed.scheme or not parsed.netloc:
        raise ValueError("Invalid GitHub repo URL")

    path = parsed.path.strip("/")

    if path.count("/") != 1:
        raise ValueError("Invalid GitHub repo URL format (expected owner/repo)")

    base_url = f"{parsed.scheme}://{parsed.netloc}"
    repo = path

    return base_url, repo


def _parse_gitlab_repo_url(repo_url: str) -> tuple[str, str]:
    parsed = urlparse(repo_url)

    if not parsed.scheme or not parsed.netloc:
        raise ValueError("Invalid GitLab repo URL")

    path_parts = [p for p in parsed.path.split("/") if p]

    if len(path_parts) < 2:
        raise ValueError("Invalid GitLab repo URL format")

    if path_parts[0].lower() == "gitlab":
        base_url = f"{parsed.scheme}://{parsed.netloc}/gitlab"
        repo = "/".join(path_parts[1:])
    else:
        base_url = f"{parsed.scheme}://{parsed.netloc}"
        repo = "/".join(path_parts)

    return base_url, repo


def extract_zip_base64(response: Any) -> str:
    def _walk(obj: Any) -> str | None:
        if isinstance(obj, str):
            try:
                obj = json.loads(obj)
            except json.JSONDecodeError:
                return None

        if isinstance(obj, list):
            for item in obj:
                result = _walk(item)
                if result:
                    return result
            return None

        if isinstance(obj, dict) and obj.get("type") == "text" and "text" in obj:
            return _walk(obj["text"])

        if isinstance(obj, dict):
            zip_section = obj.get("zip_base64")
            if isinstance(zip_section, dict):
                data = zip_section.get("data")
                if isinstance(data, dict):
                    zip_base64 = data.get("zip_base64")
                    if zip_base64:
                        return zip_base64

        return None

    zip_base64 = _walk(response)

    if not zip_base64:
        raise RuntimeError("ZIP base64 data not found in MCP response")

    return zip_base64


def _parse_manifest_payload(payload: Any) -> Dict[str, Any]:
    if isinstance(payload, dict):
        if "content" in payload:
            payload = payload["content"]
        elif "result" in payload and isinstance(payload["result"], (dict, str, list)):
            payload = payload["result"]

    if isinstance(payload, list) and payload:
        first_item = payload[0]
        if isinstance(first_item, dict) and "text" in first_item:
            payload = first_item["text"]

    if isinstance(payload, str):
        payload = json.loads(payload)

    if not isinstance(payload, dict):
        raise ValueError("Unsupported manifest format from object storage")

    return payload


def _validate_endpoint_connectivity(
    url: str,
    method: str,
    timeout: int = 5,
    payload: Any | None = None,
    headers: Dict[str, str] | None = None,
) -> tuple[bool, str, int | None]:
    try:
        req_method = method.upper()
        req_headers = headers or {}
        data = None

        if payload is not None and req_method in {"POST", "PUT", "PATCH"}:
            data = json.dumps(payload).encode("utf-8")
            if "Content-Type" not in req_headers:
                req_headers["Content-Type"] = "application/json"

        req = Request(url=url, data=data, headers=req_headers, method=req_method)
        with urlopen(req, timeout=timeout) as response:
            status_code = getattr(response, "status", None)
            return True, "Reachable", status_code
    except HTTPError as http_err:
        return True, f"Reachable with HTTP error {http_err.code}", http_err.code
    except URLError as url_err:
        return False, f"Unreachable: {str(url_err.reason)}", None
    except Exception as ex:
        _print_validation_error(f"endpoint connectivity check failed for {method} {url}", ex)
        return False, f"Unreachable: {str(ex)}", None


def _fetch_endpoint_response(
    url: str,
    method: str,
    timeout: int = 5,
    payload: Any | None = None,
    headers: Dict[str, str] | None = None,
) -> tuple[bool, str, int | None, str, str]:
    try:
        req_method = method.upper()
        req_headers = headers or {}
        data = None

        if payload is not None and req_method in {"POST", "PUT", "PATCH"}:
            data = json.dumps(payload).encode("utf-8")
            if "Content-Type" not in req_headers:
                req_headers["Content-Type"] = "application/json"

        req = Request(url=url, data=data, headers=req_headers, method=req_method)
        with urlopen(req, timeout=timeout) as response:
            status_code = getattr(response, "status", None)
            content_type = (response.headers.get("Content-Type") or "").lower()
            body = response.read().decode("utf-8", errors="replace")
            return True, "Reachable", status_code, body, content_type
    except HTTPError as http_err:
        content_type = (http_err.headers.get("Content-Type") or "").lower() if http_err.headers else ""
        try:
            body = http_err.read().decode("utf-8", errors="replace")
        except Exception:
            body = ""
        return True, f"Reachable with HTTP error {http_err.code}", http_err.code, body, content_type
    except URLError as url_err:
        return False, f"Unreachable: {str(url_err.reason)}", None, "", ""
    except Exception as ex:
        _print_validation_error(f"endpoint response fetch failed for {method} {url}", ex)
        return False, f"Unreachable: {str(ex)}", None, "", ""


def _fetch_oauth2_access_token(
    oauth_options: Dict[str, Any],
    timeout: int = 5,
    use_direct_values: bool = False,
) -> tuple[str | None, str | None]:
    token_endpoint = (oauth_options.get("token_endpoint") or "").strip()
    client_id_env = (oauth_options.get("client_id_env") or oauth_options.get("client_id") or "").strip()
    client_secret_env = (oauth_options.get("client_secret_env") or oauth_options.get("client_secret") or "").strip()
    scope = (oauth_options.get("scope") or "").strip()
    if not scope:
        scopes = oauth_options.get("scopes")
        if isinstance(scopes, list):
            scope = " ".join([str(s).strip() for s in scopes if str(s).strip()])
        elif isinstance(scopes, str):
            scope = scopes.strip()

    if not token_endpoint:
        return None, "oauth2 token_endpoint is missing"

    if use_direct_values:
        client_id = client_id_env or None
        client_secret = client_secret_env or None
    else:
        client_id = os.getenv(client_id_env) if client_id_env else None
        client_secret = os.getenv(client_secret_env) if client_secret_env else None

    if not client_id:
        if use_direct_values:
            return None, "oauth2 client_id_env value is required"
        return None, f"oauth2 client id env '{client_id_env}' is not set"
    if not client_secret:
        if use_direct_values:
            return None, "oauth2 client_secret_env value is required"
        return None, f"oauth2 client secret env '{client_secret_env}' is not set"

    token_payload = {
        "grant_type": "client_credentials",
        "client_id": client_id,
        "client_secret": client_secret,
    }
    if scope:
        token_payload["scope"] = scope

    req = Request(
        url=token_endpoint,
        data=urlencode(token_payload).encode("utf-8"),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )

    try:
        with urlopen(req, timeout=timeout) as response:
            body = response.read().decode("utf-8", errors="replace")
            parsed = json.loads(body)
            access_token = parsed.get("access_token") if isinstance(parsed, dict) else None
            if not access_token:
                return None, "oauth2 token response missing access_token"
            return str(access_token), None
    except HTTPError:
        return None, "oauth2 token request failed. Check token endpoint, client credentials, and scope"
    except Exception as ex:
        _print_validation_error("oauth2 token request failed", ex)
        return None, f"oauth2 token request failed: {str(ex)}"


def _describe_http_failure(status_code: int | None, endpoint_role: str) -> str:
    role_title = endpoint_role.capitalize()
    if status_code is None:
        return f"{role_title} endpoint did not return a valid response"
    if status_code in {401, 403}:
        return f"{role_title} endpoint authentication failed. Check auth configuration and credentials"
    if 400 <= status_code < 500:
        return f"{role_title} endpoint rejected the request. Check method, path, and request payload"
    if status_code >= 500:
        return f"{role_title} endpoint is currently unavailable due to a server error"
    return f"{role_title} endpoint returned an unexpected response"


def _build_auth_headers(
    authentication: Dict[str, Any],
    timeout: int = 5,
    auth_details: Dict[str, Any] | None = None,
) -> tuple[Dict[str, str], str | None]:
    if not isinstance(authentication, dict):
        return {}, "authentication settings are invalid"

    auth_type = (authentication.get("type") or "none").strip().lower()
    auth_options = authentication.get("options") or {}

    if auth_type == "none":
        return {}, None

    using_auth_details = isinstance(auth_details, dict)
    selected_option = auth_details if using_auth_details else auth_options.get(auth_type)
    if not isinstance(selected_option, dict):
        if isinstance(auth_details, dict):
            return {}, f"auth_details for '{auth_type}' is invalid"
        return {}, f"authentication.options.{auth_type} is missing"

    if auth_type == "bearer":
        token_env = (selected_option.get("token") or selected_option.get("token_env") or selected_option.get("value") or "").strip()
        token = token_env if using_auth_details else (os.getenv(token_env) if token_env else None)
        if not token:
            if using_auth_details:
                return {}, "auth_details token value is required"
            return {}, f"bearer token env '{token_env}' is not set"

        header_name = (selected_option.get("header_name") or selected_option.get("header") or "Authorization").strip() or "Authorization"
        prefix = (selected_option.get("prefix") or "Bearer").strip()
        auth_value = f"{prefix} {token}".strip() if prefix else token
        return {header_name: auth_value}, None

    if auth_type == "api_key":
        key_env = (selected_option.get("api_key") or selected_option.get("key") or selected_option.get("key_env") or selected_option.get("value") or "").strip()
        key_value = key_env if using_auth_details else (os.getenv(key_env) if key_env else None)
        if not key_value:
            if using_auth_details:
                return {}, "auth_details api key value is required"
            return {}, f"api key env '{key_env}' is not set"

        header_name = (selected_option.get("header_name") or selected_option.get("header") or "X-API-Key").strip() or "X-API-Key"
        return {header_name: key_value}, None

    if auth_type == "basic":
        username_env = (selected_option.get("username") or selected_option.get("username_env") or selected_option.get("user") or "").strip()
        password_env = (
            selected_option.get("password")
            or selected_option.get("password_env")
            or selected_option.get("pass")
            or ""
        )
        password_env = str(password_env)
        username = username_env if using_auth_details else (os.getenv(username_env) if username_env else None)
        password = password_env if using_auth_details else (os.getenv(password_env) if password_env else None)
        if not username:
            if using_auth_details:
                return {}, "auth_details username is required"
            return {}, f"basic auth username env '{username_env}' is not set"
        if password is None or password == "":
            if using_auth_details:
                return {}, "auth_details password is required"
            return {}, f"basic auth password env '{password_env}' is not set"

        encoded = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("utf-8")
        return {"Authorization": f"Basic {encoded}"}, None

    if auth_type == "oauth2":
        token, error = _fetch_oauth2_access_token(
            selected_option,
            timeout=timeout,
            use_direct_values=using_auth_details,
        )
        if error:
            return {}, error
        return {"Authorization": f"Bearer {token}"}, None

    return {}, f"unsupported authentication type '{auth_type}'"


def _build_custom_headers(request_headers: Any) -> tuple[Dict[str, str], str | None]:
    if request_headers is None:
        return {}, None

    if not isinstance(request_headers, list):
        return {}, None

    headers: Dict[str, str] = {}
    for item in request_headers:
        if not isinstance(item, dict):
            continue

        key = str(item.get("key") or "").strip()
        value_raw = item.get("value")
        value = "" if value_raw is None else str(value_raw).strip()

        if key and value:
            headers[key] = value

    return headers, None


def _extract_discovery_name_description(body: str, content_type: str) -> tuple[str | None, str | None]:
    if not isinstance(body, str):
        return None, None

    text = body.strip()
    if not text:
        return None, None

    is_json = "json" in (content_type or "") or text.startswith("{") or text.startswith("[")
    if is_json:
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                parsed = parsed[0] if parsed and isinstance(parsed[0], dict) else {}
            if isinstance(parsed, dict):
                name = parsed.get("name") or parsed.get("stepName") or parsed.get("title")
                description = parsed.get("description")
                return (
                    str(name).strip() if name is not None and str(name).strip() else None,
                    str(description).strip() if description is not None and str(description).strip() else None,
                )
        except Exception:
            pass

    frontmatter = extract_frontmatter(text)
    name = frontmatter.get("name") or frontmatter.get("stepName") or frontmatter.get("title")
    description = frontmatter.get("description")

    if not name:
        name_match = re.search(r"^\s*name\s*:\s*(.+)$", text, flags=re.IGNORECASE | re.MULTILINE)
        if name_match:
            name = name_match.group(1).strip()

    if not description:
        description_match = re.search(r"^\s*description\s*:\s*(.+)$", text, flags=re.IGNORECASE | re.MULTILINE)
        if description_match:
            description = description_match.group(1).strip()

    return (name if name else None, description if description else None)


def _build_validation_url(base_url: str, endpoint_path: Any) -> str:
    base = (base_url or "").strip()
    path = endpoint_path.strip() if isinstance(endpoint_path, str) else ""

    if not path:
        return base

    parsed_path = urlparse(path)
    if parsed_path.scheme in ("http", "https") and parsed_path.netloc:
        return path

    if not base:
        return path

    return urljoin(base.rstrip("/") + "/", path.lstrip("/"))


def _build_sample_value(schema: Dict[str, Any]) -> Any:
    schema_type = (schema.get("type") or "").lower() if isinstance(schema, dict) else ""

    if schema_type == "string":
        return "sample"
    if schema_type == "integer":
        return 1
    if schema_type == "number":
        return 1.0
    if schema_type == "boolean":
        return True
    if schema_type == "array":
        item_schema = schema.get("items") if isinstance(schema, dict) else None
        return [_build_sample_value(item_schema or {"type": "string"})]
    if schema_type == "object":
        props = schema.get("properties") if isinstance(schema, dict) else None
        if not isinstance(props, dict):
            return {}
        return {key: _build_sample_value(value if isinstance(value, dict) else {"type": "string"}) for key, value in props.items()}

    return "sample"


def _build_invoke_payload_from_input_schema(input_schema: Any) -> Dict[str, Any] | None:
    if not isinstance(input_schema, dict):
        return None

    properties = input_schema.get("properties")
    if not isinstance(properties, dict) or not properties:
        return None

    required = input_schema.get("required_properties")
    required_keys = [k for k in required if isinstance(k, str) and k in properties] if isinstance(required, list) else []
    target_keys = required_keys or list(properties.keys())

    payload: Dict[str, Any] = {}
    for key in target_keys:
        prop_schema = properties.get(key)
        payload[key] = _build_sample_value(prop_schema if isinstance(prop_schema, dict) else {"type": "string"})

    return payload or None


def _safe_int(value: Any, default: int) -> int:
    try:
        parsed = int(value)
        return parsed if parsed >= 0 else default
    except Exception:
        return default


def _read_setting_int(settings: Dict[str, Any], key: str) -> tuple[int | None, bool]:
    if not isinstance(settings, dict) or key not in settings:
        return None, False
    try:
        return int(settings.get(key)), True
    except Exception:
        return None, True


def _validate_deployed_manifest(
    manifest: Dict[str, Any],
    auth_details: Dict[str, Any] | None = None,
    request_headers: list[Dict[str, Any]] | None = None,
) -> tuple[list[SkillValidationViolation], Dict[str, Any]]:
    violations: list[SkillValidationViolation] = []
    validated_at = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")

    def add_violation(section: str, message: str):
        violations.append(SkillValidationViolation(section=section, message=message))

    skill_connection = manifest.get("skill_connection") or {}
    if not isinstance(skill_connection, dict):
        add_violation("Manifest", "skill_connection is missing or invalid")
        return violations, manifest

    contribution_type = (manifest.get("contributionType") or "").strip().lower()
    if contribution_type and contribution_type != "deployed":
        add_violation("Manifest", "contributionType must be Deployed for deployed skill validation")

    if manifest.get("isExecutable") is not True:
        add_violation("Manifest", "isExecutable must be true for deployed executable skill")

    request_protocol = (skill_connection.get("request_protocol") or "").strip().lower()
    if request_protocol != "rest":
        add_violation("Protocol", "request_protocol must be REST for deployed validation")

    authentication = skill_connection.get("authentication") or {}
    auth_type = (authentication.get("type") or "").strip().lower()
    auth_options = authentication.get("options") or {}
    auth_details_payload = auth_details if isinstance(auth_details, dict) else None
    allowed_auth_types = {"none", "bearer", "api_key", "basic", "oauth2"}
    request_headers_payload = request_headers if isinstance(request_headers, list) else skill_connection.get("request_headers")

    custom_headers, custom_headers_error = _build_custom_headers(request_headers_payload)
    if custom_headers_error:
        add_violation("Configuration", custom_headers_error)

    if auth_type not in allowed_auth_types:
        if not custom_headers:
            add_violation("Authentication", "authentication.type must be one of none/bearer/api_key/basic/oauth2")
    elif auth_type != "none":
        selected_option = auth_details_payload
        if not isinstance(selected_option, dict):
            add_violation("Authentication", "auth_details is required as a JSON object when authentication.type is not none")
        elif auth_type == "bearer":
            has_token = bool(str(selected_option.get("token") or selected_option.get("token_env") or selected_option.get("value") or "").strip())
            if not has_token:
                add_violation("Authentication", "auth_details must include token/token_env/value for bearer auth")
        elif auth_type == "api_key":
            has_key = bool(str(selected_option.get("api_key") or selected_option.get("key") or selected_option.get("key_env") or selected_option.get("value") or "").strip())
            if not has_key:
                add_violation("Authentication", "auth_details must include api_key/key/key_env/value for api_key auth")
        elif auth_type == "basic":
            has_username = bool(str(selected_option.get("username") or selected_option.get("username_env") or selected_option.get("user") or "").strip())
            has_password = bool(str(selected_option.get("password") or selected_option.get("password_env") or selected_option.get("pass") or "").strip())
            if not (has_username and has_password):
                add_violation("Authentication", "auth_details must include username/username_env and password/password_env for basic auth")
        elif auth_type == "oauth2":
            token_endpoint = bool(str(selected_option.get("token_endpoint") or "").strip())
            has_client_id = bool(str(selected_option.get("client_id") or selected_option.get("client_id_env") or "").strip())
            has_client_secret = bool(str(selected_option.get("client_secret") or selected_option.get("client_secret_env") or "").strip())
            if not token_endpoint or not has_client_id or not has_client_secret:
                add_violation(
                    "Authentication",
                    "auth_details must include token_endpoint, client_id/client_id_env and client_secret/client_secret_env for oauth2",
                )

    endpoints = skill_connection.get("endpoints")
    if not isinstance(endpoints, list) or len(endpoints) == 0:
        add_violation("Endpoint", "skill_connection.endpoints is required")
        return violations, manifest

    required_roles = {"invoke", "discovery", "health"}
    found_roles: set[str] = set()
    allowed_methods = {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"}
    methods_with_body = {"POST", "PUT", "PATCH"}
    settings = ((skill_connection.get("configuration") or {}).get("settings") or {})

    request_timeout, has_request_timeout = _read_setting_int(settings, "request_timeout")
    connection_timeout, has_connection_timeout = _read_setting_int(settings, "connection_timeout")
    retry_attempts, has_retry_attempts = _read_setting_int(settings, "retry_attempts")
    retry_delay, has_retry_delay = _read_setting_int(settings, "retry_delay")

    if has_request_timeout and request_timeout is None:
        add_violation("Configuration", "configuration.settings.request_timeout must be an integer")
    if has_connection_timeout and connection_timeout is None:
        add_violation("Configuration", "configuration.settings.connection_timeout must be an integer")
    if has_retry_attempts and retry_attempts is None:
        add_violation("Configuration", "configuration.settings.retry_attempts must be an integer")
    if has_retry_delay and retry_delay is None:
        add_violation("Configuration", "configuration.settings.retry_delay must be an integer")

    if has_request_timeout and request_timeout is not None and request_timeout <= 0:
        add_violation("Configuration", "configuration.settings.request_timeout must be greater than 0")
    if (not has_request_timeout) and has_connection_timeout and connection_timeout is not None and connection_timeout <= 0:
        add_violation("Configuration", "configuration.settings.connection_timeout must be greater than 0")
    if has_retry_attempts and retry_attempts is not None and retry_attempts < 0:
        add_violation("Configuration", "configuration.settings.retry_attempts cannot be negative")
    if has_retry_delay and retry_delay is not None and retry_delay < 0:
        add_violation("Configuration", "configuration.settings.retry_delay cannot be negative")

    timeout = 5
    if has_request_timeout and request_timeout is not None:
        timeout = request_timeout
    elif has_connection_timeout and connection_timeout is not None:
        timeout = connection_timeout

    if timeout <= 0:
        timeout = 5

    retry_attempts = retry_attempts if retry_attempts is not None and retry_attempts >= 0 else 0
    retry_delay = retry_delay if retry_delay is not None and retry_delay >= 0 else 0

    input_schema = manifest.get("input_schema")
    invoke_payload = _build_invoke_payload_from_input_schema(input_schema)
    auth_headers, auth_error = _build_auth_headers(
        authentication,
        timeout=int(timeout),
        auth_details=auth_details_payload,
    ) if auth_type in allowed_auth_types else ({}, None)
    if auth_error:
        add_violation("Authentication", f"Request auth setup failed: {auth_error}")

    combined_headers: Dict[str, str] = dict(auth_headers)
    combined_headers.update(custom_headers)

    endpoints_by_role: Dict[str, Dict[str, Any]] = {}

    for endpoint in endpoints:
        if not isinstance(endpoint, dict):
            add_violation("Endpoint", "each endpoint entry must be an object")
            continue

        endpoint_role = next((role for role in required_roles if role in endpoint), None)
        if not endpoint_role:
            add_violation("Endpoint", "endpoint role must be one of invoke/discovery/health")
            continue

        if endpoint_role and endpoint_role not in endpoints_by_role:
            endpoints_by_role[endpoint_role] = endpoint
        elif endpoint_role and endpoint_role in endpoints_by_role:
            add_violation("Endpoint", f"duplicate endpoint role found: {endpoint_role}")

    for endpoint_role in ["health", "discovery", "invoke"]:
        endpoint = endpoints_by_role.get(endpoint_role)
        if not endpoint:
            continue

        endpoint_url = (endpoint.get("url") or "").strip()
        endpoint_path = endpoint.get(endpoint_role)
        validation_url = _build_validation_url(endpoint_url, endpoint_path)
        endpoint_method = (endpoint.get("method") or "").strip().upper()

        endpoint_validation = {
            "status": "failed",
            "message": "Not validated",
            "http_status": None,
            "validated_at": validated_at,
        }

        found_roles.add(endpoint_role)

        parsed_url = urlparse(validation_url)
        if parsed_url.scheme not in ("http", "https") or not parsed_url.netloc:
            add_violation("Endpoint", f"{endpoint_role} endpoint has invalid URL")
            endpoint_validation["message"] = "Invalid URL"
            endpoint_validation["validated_url"] = validation_url
            endpoint["validation"] = endpoint_validation
            continue

        if endpoint_method not in allowed_methods:
            add_violation("Endpoint", f"{endpoint_role} endpoint has invalid method")
            endpoint_validation["message"] = "Invalid HTTP method"
            endpoint["validation"] = endpoint_validation
            continue

        request_payload = (
            invoke_payload
            if endpoint_role == "invoke" and endpoint_method in methods_with_body and invoke_payload is not None
            else None
        )

        invoke_schema_error = None
        if endpoint_role == "invoke" and endpoint_method in methods_with_body:
            if not isinstance(input_schema, dict):
                invoke_schema_error = f"input_schema is required for invoke endpoint method {endpoint_method}"
            elif invoke_payload is None:
                invoke_schema_error = "input_schema.properties must define at least one field for invoke request payload"

            if invoke_schema_error:
                add_violation("Invoke", invoke_schema_error)

        response_body, response_content_type = "", ""
        attempts = max(0, retry_attempts) + 1
        reachable, message, http_status = False, "Unreachable", None

        for attempt in range(attempts):
            if endpoint_role == "discovery":
                reachable, message, http_status, response_body, response_content_type = _fetch_endpoint_response(
                    validation_url,
                    endpoint_method,
                    timeout=int(timeout),
                    headers=combined_headers,
                )
            else:
                reachable, message, http_status = _validate_endpoint_connectivity(
                    validation_url,
                    endpoint_method,
                    timeout=int(timeout),
                    payload=request_payload,
                    headers=combined_headers,
                )

            if reachable:
                break

            if attempt < attempts - 1 and retry_delay > 0:
                time.sleep(retry_delay)

        endpoint_status_passed = reachable
        endpoint_message = message

        if endpoint_role == "invoke":
            if not reachable:
                endpoint_message = f"Invoke endpoint unreachable for {endpoint_method} {validation_url}: {message}"
            elif http_status is None:
                endpoint_status_passed = False
                endpoint_message = "Invoke endpoint did not return a valid response"
            elif http_status < 200 or http_status >= 300:
                endpoint_status_passed = False
                endpoint_message = _describe_http_failure(http_status, endpoint_role)

            if invoke_schema_error:
                endpoint_status_passed = False
                if endpoint_message:
                    endpoint_message = f"{endpoint_message}; {invoke_schema_error}"
                else:
                    endpoint_message = invoke_schema_error
        elif endpoint_role in {"health", "discovery"}:
            if not reachable:
                endpoint_message = f"{endpoint_role} endpoint validation failed for {endpoint_method} {validation_url}: {message}"
            elif http_status != 200:
                endpoint_status_passed = False
                endpoint_message = f"{endpoint_role.capitalize()} endpoint must return HTTP 200"
        elif not reachable:
            endpoint_message = f"{endpoint_role} endpoint validation failed for {endpoint_method} {validation_url}: {message}"

        if not endpoint_status_passed:
            add_violation("Endpoint", endpoint_message)

        if endpoint_role == "discovery" and reachable and endpoint_status_passed:
            discovery_name, discovery_description = _extract_discovery_name_description(response_body, response_content_type)
            if not discovery_name:
                add_violation("Discovery", "discovery response must include name")
            if not discovery_description:
                add_violation("Discovery", "discovery response must include description")

        endpoint_validation["status"] = "passed" if endpoint_status_passed else "failed"
        endpoint_validation["message"] = endpoint_message
        endpoint_validation["http_status"] = http_status
        endpoint_validation["validated_url"] = validation_url
        if endpoint_role == "discovery":
            endpoint_validation["response_content_type"] = response_content_type
        if endpoint_role == "invoke":
            endpoint_validation["payload_tested"] = request_payload is not None
        endpoint["validation"] = endpoint_validation

    missing_roles = required_roles - found_roles
    if missing_roles:
        add_violation("Endpoint", f"Missing required endpoint roles: {', '.join(sorted(missing_roles))}")

    return violations, manifest


async def clone_repo(
    repo_url: str,
    token: str,
    agent_name: str,
    base_dir: Path,
    contribution_id: str,
    branch: str = "master",
    scm_type: str = "gitlab",
    mcp_servers: Optional[Dict] = None,
) -> Path:
    base_url, repo = None, None
    if scm_type == "ado":
        base_url, repo = "", ""
    elif scm_type == "gitlab":
        base_url, repo = _parse_gitlab_repo_url(repo_url)
    elif scm_type == "github":
        base_url, repo = _parse_github_repo_url(repo_url)

    safe_agent_name = agent_name.replace(" ", "")
    workspace = base_dir / f"{contribution_id}_{safe_agent_name}"
    workspace.mkdir(parents=True, exist_ok=True)

    client = MultiServerMCPClient(mcp_servers or {})
    tools_list = await client.get_tools()
    tools = {tool.name: tool for tool in tools_list}

    if "download_repo_zip" not in tools:
        raise RuntimeError("download_repo_zip tool not found")

    download_zip_tool = tools["download_repo_zip"]
    response = await download_zip_tool.ainvoke(
        {
            "scm_type": scm_type,
            "base_url": base_url,
            "repo": repo,
            "branch": branch,
            "token": token,
        }
    )

    zip_base64 = extract_zip_base64(response)

    if not zip_base64:
        raise RuntimeError("ZIP base64 data not returned by download_repo_zip")

    try:
        zip_bytes = base64.b64decode(zip_base64)
    except Exception as e:
        raise RuntimeError("Failed to decode base64 ZIP") from e

    try:
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
            z.extractall(workspace)
    except zipfile.BadZipFile:
        raise RuntimeError("Decoded content is not a valid ZIP archive")

    return workspace


class ValidateSkillContributionMutation(Mutation):
    class Arguments:
        skill_id = NonNull(Int)
        lang = graphene.String()

    Output = ValidateSkillContributionOutputSchema

    @staticmethod
    def _find_file(workspace: Path, candidates: list[str]) -> Optional[Path]:
        for candidate in candidates:
            found = list(workspace.rglob(candidate))
            if found:
                return found[0]
        return None

    @require_roles_with_response(ValidateSkillContributionOutputSchema, ADMIN, CONTRIBUTOR)
    async def mutate(self, info, **kwargs):
        violations = []
        temp_dir = None
        user = info.context.get("user") if info and info.context else {}
        updated_by = (
            user.get("username")
            or ((user.get("email") or "").split("@")[0] if isinstance(user, dict) else None)
        ) if isinstance(user, dict) else None

        def add_violation(section, message):
            violations.append(SkillValidationViolation(section=section, message=message))

        try:
            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            skill_details = await fetch_skill_details(db_pool, kwargs["skill_id"])
            if not skill_details:
                return ValidateSkillContributionOutputSchema(
                    status_code=404,
                    status_message="Skill contribution not found",
                    result="FAIL",
                    skill_id=kwargs["skill_id"],
                    violations=violations,
                    translated_status_message="Skill contribution not found",
                    translated_result="FAIL",
                )

            db_contribution_id = str(skill_details.get("contribution_id") or "")

            skill_type = (skill_details.get("type") or "").strip().lower()

            if skill_type == "deployed":
                return ValidateSkillContributionOutputSchema(
                    status_code=400,
                    status_message="Use validateDeployedSkillContribution for deployed skill validation",
                    result="FAIL",
                    skill_id=kwargs["skill_id"],
                    violations=violations,
                    translated_status_message="Use validateDeployedSkillContribution for deployed skill validation",
                    translated_result="FAIL",
                )

            scm_details = await fetch_scm_config()
            scm = scm_details[0]
            token_name = scm.token_name
            scm_type = {
                "GitHub Enterprise": "github",
                "GitLab": "gitlab",
                "Azure Devops": "ado",
            }.get(scm.scm_name, "gitlab")

            mcp_servers = {
                "MCP_STORE": {
                    "url": f"{os.getenv('SCM_MCP_URL')}",
                    "transport": "streamable_http",
                }
            }

            repo_url = skill_details.get("repo_url")
            branch = skill_details.get("branch")
            contribution_id = db_contribution_id or str(kwargs["skill_id"])
            skill_name = skill_details.get("name") or "skill"

            if not repo_url:
                add_violation("Repository", "repo_url is missing for this skill contribution")
            if not branch:
                add_violation("Repository", "branch is missing for this skill contribution")

            temp_dir = Path(tempfile.mkdtemp(prefix="skill_validation_"))

            workspace = None
            if repo_url and branch:
                try:
                    workspace = await clone_repo(
                        repo_url=repo_url,
                        token=token_name.strip(),
                        agent_name=skill_name,
                        base_dir=temp_dir,
                        contribution_id=contribution_id,
                        branch=branch,
                        scm_type=scm_type,
                        mcp_servers=mcp_servers,
                    )
                except Exception as e:
                    add_violation("Repository", f"Failed to download/extract repository: {str(e)}")

            if workspace:
                skill_file = ValidateSkillContributionMutation._find_file(
                    workspace,
                    ["SKILLS.md", "SKILL.md", "Skills.md", "Skill.md"],
                )
                if not skill_file:
                    add_violation("Repository", "SKILLS.md/SKILL.md not found in repository")
                else:
                    try:
                        content = skill_file.read_text(encoding="utf-8")
                        if not content.strip():
                            add_violation("Repository", "SKILLS.md/SKILL.md is empty")
                        else:
                            _, validation_results = validate_skill_markdown(content)
                            for section, details in validation_results.items():
                                if not details.get("valid"):
                                    add_violation("Markdown", f"{section}: {details.get('message')}")
                    except Exception as e:
                        add_violation("Repository", f"Unable to read skill markdown: {str(e)}")

            result = "PASS" if len(violations) == 0 else "FAIL"
            db_status = "validated" if result == "PASS" else "failed"

            updated = await update_skill_status(
                db_pool=db_pool,
                skill_id=kwargs["skill_id"],
                status=db_status,
                updated_by=updated_by,
            )

            if not updated:
                return ValidateSkillContributionOutputSchema(
                    status_code=500,
                    status_message="Failed to update skill validation status",
                    result=result,
                    skill_id=kwargs["skill_id"],
                    violations=violations,
                    translated_status_message="Failed to update skill validation status",
                    translated_result=result,
                )

            manifest_path = f"contribution/skill/{contribution_id}/manifest/manifest.json"
            await update_data_object_store(
                file_path=manifest_path,
                file_name="manifest.json",
                updates={
                    "validation": {
                        "result": result,
                        "validated_at": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                        "validated_by": updated_by or "system",
                    }
                },
            )

            # Translate status message and result separately
            lang = kwargs.get("lang", "en-English")
            status_base_message = "Skill validation completed"
            result_text = result  # "PASS" or "FAIL"

            # Prepare for translation - translate message and result separately
            translation_payload = [
                {"message": status_base_message},
                {"result": result_text}
            ]

            # Add violations to translation payload
            for i, violation in enumerate(violations):
                translation_payload.append({f"violation_section_{i}": violation.section})
                translation_payload.append({f"violation_message_{i}": violation.message})

            # Define fields to translate
            translation_fields = ["message", "result"]
            for i in range(len(violations)):
                translation_fields.append(f"violation_section_{i}")
                translation_fields.append(f"violation_message_{i}")

            translated_data = await get_agents(translation_payload, lang, translation_fields)

            # Get translated message and result
            translated_message = translated_data[0]["message"] if translated_data and len(translated_data) > 0 else status_base_message
            translated_result = translated_data[1]["result"] if translated_data and len(translated_data) > 1 else result_text

            # Create violations with translations
            translated_violations = []
            for i, violation in enumerate(violations):
                translated_section = violation.section
                translated_message_text = violation.message

                # Get translations from the response
                section_idx = 2 + (i * 2)  # Starting after message and result
                message_idx = section_idx + 1

                if translated_data and len(translated_data) > section_idx:
                    translated_section = translated_data[section_idx].get(f"violation_section_{i}", violation.section)
                if translated_data and len(translated_data) > message_idx:
                    translated_message_text = translated_data[message_idx].get(f"violation_message_{i}", violation.message)

                translated_violations.append(
                    SkillValidationViolation(
                        section=violation.section,
                        message=violation.message,
                        translated_section=translated_section,
                        translated_message=translated_message_text,
                    )
                )

            return ValidateSkillContributionOutputSchema(
                status_code=200,
                status_message=status_base_message,
                result=result,
                skill_id=kwargs["skill_id"],
                violations=translated_violations,
                translated_status_message=translated_message,
                translated_result=translated_result,
            )

        except Exception as e:
            _print_validation_error("skill validation mutation failed", e)
            return ValidateSkillContributionOutputSchema(
                status_code=500,
                status_message=f"Skill validation failed: {str(e)}",
                result="FAIL",
                skill_id=kwargs.get("skill_id"),
                violations=violations,
                translated_status_message=f"Skill validation failed: {str(e)}",
                translated_result="FAIL",
            )
        finally:
            if temp_dir and temp_dir.exists():
                shutil.rmtree(temp_dir, ignore_errors=True)


