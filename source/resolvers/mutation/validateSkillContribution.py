import base64
import io
import json
import os
import re
import shutil
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse, urljoin
from urllib.request import Request, urlopen

from dotenv import load_dotenv
from graphene import Mutation, Int, NonNull
from langchain_mcp_adapters.client import MultiServerMCPClient

from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.validateSkillContributionSchema import (
    ValidateSkillContributionOutputSchema,
    SkillValidationViolation,
)
from services.contributeService import (
    update_skill_status,
    fetch_skill_details,
    fetch_from_object_store,
    upload_to_object_store,
)
from services.fetchSCMConfigService import fetch_scm_config
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR


if os.path.exists(".env"):
    load_dotenv()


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
        return False, f"Unreachable: {str(ex)}", None, "", ""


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


def _validate_deployed_manifest(manifest: Dict[str, Any]) -> tuple[list[SkillValidationViolation], Dict[str, Any]]:
    violations: list[SkillValidationViolation] = []
    validated_at = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")

    def add_violation(section: str, message: str):
        violations.append(SkillValidationViolation(section=section, line=0, message=message))

    skill_connection = manifest.get("skill_connection") or {}
    if not isinstance(skill_connection, dict):
        add_violation("Manifest", "skill_connection is missing or invalid")
        return violations, manifest

    contribution_type = (manifest.get("contributionType") or "").strip().lower()
    if contribution_type and contribution_type != "deployed":
        add_violation("Manifest", "contributionType must be Deployed for deployed skill validation")

    if skill_connection.get("is_executable") is not True:
        add_violation("Manifest", "skill_connection.is_executable must be true for deployed executable skill")

    request_protocol = (skill_connection.get("request_protocol") or "").strip().lower()
    if request_protocol != "rest":
        add_violation("Protocol", "request_protocol must be REST for deployed validation")

    authentication = skill_connection.get("authentication") or {}
    auth_type = (authentication.get("type") or "").strip().lower()
    auth_options = authentication.get("options") or {}
    allowed_auth_types = {"none", "bearer", "api_key", "basic", "oauth2"}

    if auth_type not in allowed_auth_types:
        add_violation("Authentication", "authentication.type must be one of none/bearer/api_key/basic/oauth2")
    elif auth_type != "none":
        selected_option = auth_options.get(auth_type)
        if not isinstance(selected_option, dict):
            add_violation("Authentication", f"authentication.options.{auth_type} is missing")
        elif auth_type == "bearer" and not selected_option.get("token_env"):
            add_violation("Authentication", "authentication.options.bearer.token_env is required")
        elif auth_type == "api_key" and not selected_option.get("key_env"):
            add_violation("Authentication", "authentication.options.api_key.key_env is required")
        elif auth_type == "basic" and (not selected_option.get("username_env") or not selected_option.get("password_env")):
            add_violation("Authentication", "authentication.options.basic.username_env and password_env are required")
        elif auth_type == "oauth2":
            required_fields = ["token_endpoint", "client_id_env", "client_secret_env"]
            missing = [field for field in required_fields if not selected_option.get(field)]
            if missing:
                add_violation("Authentication", f"authentication.options.oauth2 missing fields: {', '.join(missing)}")

    endpoints = skill_connection.get("endpoints")
    if not isinstance(endpoints, list) or len(endpoints) == 0:
        add_violation("Endpoints", "skill_connection.endpoints is required")
        return violations, manifest

    required_roles = {"invoke", "discovery", "health"}
    found_roles: set[str] = set()
    allowed_methods = {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"}
    timeout = (
        (((skill_connection.get("configuration") or {}).get("settings") or {}).get("request_timeout"))
        or 5
    )

    input_schema = manifest.get("input_schema")
    invoke_payload = _build_invoke_payload_from_input_schema(input_schema)

    endpoints_by_role: Dict[str, Dict[str, Any]] = {}

    for endpoint in endpoints:
        if not isinstance(endpoint, dict):
            add_violation("Endpoints", "each endpoint entry must be an object")
            continue

        endpoint_role = next((role for role in required_roles if role in endpoint), None)
        if not endpoint_role:
            add_violation("Endpoints", "endpoint role must be one of invoke/discovery/health")
            continue

        if endpoint_role and endpoint_role not in endpoints_by_role:
            endpoints_by_role[endpoint_role] = endpoint
        elif endpoint_role and endpoint_role in endpoints_by_role:
            add_violation("Endpoints", f"duplicate endpoint role found: {endpoint_role}")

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
            add_violation("Endpoints", f"{endpoint_role} endpoint has invalid URL")
            endpoint_validation["message"] = "Invalid URL"
            endpoint_validation["validated_url"] = validation_url
            endpoint["validation"] = endpoint_validation
            continue

        if endpoint_method not in allowed_methods:
            add_violation("Endpoints", f"{endpoint_role} endpoint has invalid method")
            endpoint_validation["message"] = "Invalid HTTP method"
            endpoint["validation"] = endpoint_validation
            continue

        request_payload = (
            invoke_payload
            if endpoint_role == "invoke" and endpoint_method in {"POST", "PUT", "PATCH"} and invoke_payload is not None
            else None
        )

        if endpoint_role == "discovery":
            reachable, message, http_status, response_body, response_content_type = _fetch_endpoint_response(
                validation_url,
                endpoint_method,
                timeout=int(timeout),
            )
        else:
            reachable, message, http_status = _validate_endpoint_connectivity(
                validation_url,
                endpoint_method,
                timeout=int(timeout),
                payload=request_payload,
            )
            response_body, response_content_type = "", ""

        if not reachable:
            add_violation("Endpoints", f"{endpoint_role} endpoint validation failed: {message}")

        if endpoint_role == "discovery" and reachable:
            discovery_name, discovery_description = _extract_discovery_name_description(response_body, response_content_type)
            if not discovery_name:
                add_violation("Discovery", "discovery response must include name")
            if not discovery_description:
                add_violation("Discovery", "discovery response must include description")

        endpoint_validation["status"] = "passed" if reachable else "failed"
        endpoint_validation["message"] = message
        endpoint_validation["http_status"] = http_status
        endpoint_validation["validated_url"] = validation_url
        if endpoint_role == "discovery":
            endpoint_validation["response_content_type"] = response_content_type
        if endpoint_role == "invoke":
            endpoint_validation["payload_tested"] = request_payload is not None
        endpoint["validation"] = endpoint_validation

    missing_roles = required_roles - found_roles
    if missing_roles:
        add_violation("Endpoints", f"Missing required endpoint roles: {', '.join(sorted(missing_roles))}")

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

        def add_violation(section, line, message):
            violations.append(SkillValidationViolation(section=section, line=line, message=message))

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
                )

            db_contribution_id = str(skill_details.get("contribution_id") or "")

            skill_type = (skill_details.get("type") or "").strip().lower()

            if skill_type == "deployed":
                contribution_id = db_contribution_id or str(kwargs["skill_id"])
                file_path = f"contribution/skill/{contribution_id}/manifest/manifest.json"

                manifest_raw = await fetch_from_object_store(file_path=file_path, file_name="manifest.json")
                manifest = _parse_manifest_payload(manifest_raw)

                deployed_violations, updated_manifest = _validate_deployed_manifest(manifest)
                violations.extend(deployed_violations)

                updated_manifest["validation"] = {
                    "result": "PASS" if len(violations) == 0 else "FAIL",
                    "validated_at": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                    "validated_by": updated_by,
                }

                await upload_to_object_store(
                    content=updated_manifest,
                    file_name="manifest.json",
                    file_path=file_path,
                )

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
                    )

                return ValidateSkillContributionOutputSchema(
                    status_code=200,
                    status_message="Skill validation completed",
                    result=result,
                    skill_id=kwargs["skill_id"],
                    violations=violations,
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
                add_violation("Repository", 0, "repo_url is missing for this skill contribution")
            if not branch:
                add_violation("Repository", 0, "branch is missing for this skill contribution")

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
                    add_violation("Repository", 0, f"Failed to download/extract repository: {str(e)}")

            if workspace:
                skill_file = ValidateSkillContributionMutation._find_file(
                    workspace,
                    ["SKILLS.md", "SKILL.md", "Skills.md", "Skill.md"],
                )
                if not skill_file:
                    add_violation("Repository", 0, "SKILLS.md/SKILL.md not found in repository")
                else:
                    try:
                        content = skill_file.read_text(encoding="utf-8")
                        if not content.strip():
                            add_violation("Repository", 0, "SKILLS.md/SKILL.md is empty")
                        else:
                            _, validation_results = validate_skill_markdown(content)
                            for section, details in validation_results.items():
                                if not details.get("valid"):
                                    add_violation("Markdown", 0, f"{section}: {details.get('message')}")
                    except Exception as e:
                        add_violation("Repository", 0, f"Unable to read skill markdown: {str(e)}")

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
                )

            return ValidateSkillContributionOutputSchema(
                status_code=200,
                status_message="Skill validation completed",
                result=result,
                skill_id=kwargs["skill_id"],
                violations=violations,
            )

        except Exception as e:
            return ValidateSkillContributionOutputSchema(
                status_code=500,
                status_message=f"Skill validation failed: {str(e)}",
                result="FAIL",
                skill_id=kwargs.get("skill_id"),
                violations=violations,
            )
        finally:
            if temp_dir and temp_dir.exists():
                shutil.rmtree(temp_dir, ignore_errors=True)
