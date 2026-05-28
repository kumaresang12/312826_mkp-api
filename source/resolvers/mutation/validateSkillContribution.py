import base64
import io
import json
import os
import re
import zipfile
from pathlib import Path
from typing import Dict, Optional, Any
from urllib import request
from urllib.parse import urlparse

from langchain_mcp_adapters.client import MultiServerMCPClient
from graphene import Mutation, Int, NonNull, String, Boolean
from dotenv import load_dotenv

from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.validateSkillContributionSchema import (
    ValidateSkillContributionOutputSchema,
    SkillValidationViolation,
)
from services.contributeService import update_skill_status
from services.fetchSCMConfigService import fetch_scm_config
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR

if os.path.exists(".env"):
    load_dotenv()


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
        repo_url = NonNull(String)
        branch = NonNull(String)
        name = String()
        contribution_id = String()
        is_executable = Boolean(default_value=False)
        endpoint_url = String()

    Output = ValidateSkillContributionOutputSchema

    @staticmethod
    def _find_required_heading(content_lines, heading):
        pattern = re.compile(r"^\s{0,3}#{1,6}\s+" + re.escape(heading) + r"\s*$", re.IGNORECASE)
        for idx, line in enumerate(content_lines, start=1):
            if pattern.match(line):
                return idx
        return None

    @staticmethod
    def _get_section_block(content_lines, section_heading):
        heading_pattern = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*$")
        target = section_heading.strip().lower()
        start = None
        start_line = None

        for idx, line in enumerate(content_lines, start=1):
            m = heading_pattern.match(line)
            if m and m.group(1).strip().lower() == target:
                start = idx
                start_line = idx
                break

        if start is None:
            return None, None

        end = len(content_lines)
        for idx in range(start, len(content_lines)):
            if heading_pattern.match(content_lines[idx]):
                end = idx + 1
                break

        return content_lines[start:end], start_line

    @staticmethod
    def _extract_frontmatter(content_lines):
        violations = []
        if not content_lines:
            violations.append(("Frontmatter", 1, "Missing YAML frontmatter block"))
            return {}, violations

        start_idx = None
        for idx, line in enumerate(content_lines):
            cleaned = line.replace("\ufeff", "").strip()
            if cleaned:
                start_idx = idx
                break

        if start_idx is None:
            violations.append(("Frontmatter", 1, "Missing YAML frontmatter block"))
            return {}, violations

        if content_lines[start_idx].replace("\ufeff", "").strip() != "---":
            violations.append(("Frontmatter", start_idx + 1, "Missing YAML frontmatter block"))
            return {}, violations

        end_idx = None
        for idx in range(start_idx + 1, len(content_lines)):
            if content_lines[idx].replace("\ufeff", "").strip() == "---":
                end_idx = idx
                break

        if end_idx is None:
            violations.append(("Frontmatter", start_idx + 1, "Unclosed YAML frontmatter block"))
            return {}, violations

        frontmatter = {}
        for line_idx in range(start_idx + 1, end_idx):
            line = content_lines[line_idx].strip()
            if not line or line.startswith("#"):
                continue
            if ":" not in line:
                violations.append(("Frontmatter", line_idx + 1, f"Invalid frontmatter line: {line}"))
                continue
            key, value = line.split(":", 1)
            frontmatter[key.strip()] = value.strip().strip('"').strip("'")

        return frontmatter, violations

    @staticmethod
    def _extract_first_json_block(section_lines):
        if not section_lines:
            return None

        in_fence = False
        fence_lines = []
        for line in section_lines:
            stripped = line.strip()
            if stripped.startswith("```"):
                if not in_fence:
                    in_fence = True
                    fence_lines = []
                else:
                    content = "\n".join(fence_lines).strip()
                    return content
                continue

            if in_fence:
                fence_lines.append(line)

        return None

    @staticmethod
    def _check_endpoint(url):
        with request.urlopen(url, timeout=5) as response:
            body = response.read().decode("utf-8")
            return response.status, body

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
        is_executable = kwargs.get("is_executable", False)

        def add_violation(section, line, message):
            violations.append(SkillValidationViolation(section=section, line=line, message=message))

        try:
            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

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

            contribution_id = kwargs.get("contribution_id") or str(kwargs["skill_id"])
            skill_name = kwargs.get("name") or "skill"
            base_dir = Path("./tmp/skill_validation")

            try:
                workspace = await clone_repo(
                    repo_url=kwargs["repo_url"],
                    token=token_name.strip(),
                    agent_name=skill_name,
                    base_dir=base_dir,
                    contribution_id=contribution_id,
                    branch=kwargs["branch"],
                    scm_type=scm_type,
                    mcp_servers=mcp_servers,
                )
            except Exception as e:
                add_violation("Repository", 0, f"Failed to download/extract repository: {str(e)}")
                workspace = None

            content_lines = []
            schema_obj = None
            input_section_line = 0
            output_section_line = 0

            if workspace:
                skill_file = ValidateSkillContributionMutation._find_file(workspace, ["SKILLS.md", "SKILL.md", "Skills.md", "Skill.md"])
                if not skill_file:
                    add_violation("Repository", 0, "SKILLS.md/SKILL.md not found in repository")
                else:
                    try:
                        content_lines = skill_file.read_text(encoding="utf-8").splitlines()
                    except Exception as e:
                        add_violation("Repository", 0, f"Unable to read skill markdown: {str(e)}")

                if is_executable:
                    schema_file = ValidateSkillContributionMutation._find_file(workspace, ["schema.json"])
                    if not schema_file:
                        add_violation("schema.json", 0, "schema.json not found in repository")
                    else:
                        try:
                            schema_obj = json.loads(schema_file.read_text(encoding="utf-8"))
                        except Exception as e:
                            add_violation("schema.json", 0, f"Invalid schema.json: {str(e)}")

            frontmatter, fm_violations = ValidateSkillContributionMutation._extract_frontmatter(content_lines)
            for section, line, message in fm_violations:
                add_violation(section, line, message)

            required_frontmatter = ["name", "description", "argument-hint", "user-invocable"]
            for key in required_frontmatter:
                value = frontmatter.get(key)
                if value is None or value == "":
                    add_violation("Frontmatter", 1, f"Missing required key: {key}")

            user_invocable = frontmatter.get("user-invocable")
            if user_invocable is not None and str(user_invocable).lower() not in ["true", "false"]:
                add_violation("Frontmatter", 1, "user-invocable must be boolean (true/false)")

            if is_executable:
                required_sections = [
                    "What This Skill Produces",
                    "Procedure",
                    "Input example JSON",
                    "Output example JSON",
                ]

                for heading in required_sections:
                    line_no = ValidateSkillContributionMutation._find_required_heading(content_lines, heading)
                    if not line_no:
                        add_violation("Section", 0, f"Missing required heading: {heading}")
                    else:
                        section_block, section_line = ValidateSkillContributionMutation._get_section_block(content_lines, heading)
                        if not section_block or not any(l.strip() for l in section_block):
                            add_violation(heading, section_line or line_no, "Section is empty")

                placeholder_pattern = re.compile(r"\b(tbd|todo|xxx)\b", re.IGNORECASE)
                for idx, line in enumerate(content_lines, start=1):
                    if placeholder_pattern.search(line):
                        add_violation("Quality", idx, "Placeholder text found (TBD/todo/xxx)")

                input_section_lines, input_section_line = ValidateSkillContributionMutation._get_section_block(content_lines, "Input example JSON")
                output_section_lines, output_section_line = ValidateSkillContributionMutation._get_section_block(content_lines, "Output example JSON")

                input_obj = None
                output_obj = None

                input_json_block = ValidateSkillContributionMutation._extract_first_json_block(input_section_lines)
                if not input_json_block:
                    add_violation("Input example JSON", input_section_line or 0, "Missing JSON code block")
                else:
                    try:
                        input_obj = json.loads(input_json_block)
                    except Exception as e:
                        add_violation("Input example JSON", input_section_line or 0, f"Malformed JSON block: {str(e)}")

                output_json_block = ValidateSkillContributionMutation._extract_first_json_block(output_section_lines)
                if not output_json_block:
                    add_violation("Output example JSON", output_section_line or 0, "Missing JSON code block")
                else:
                    try:
                        output_obj = json.loads(output_json_block)
                    except Exception as e:
                        add_violation("Output example JSON", output_section_line or 0, f"Malformed JSON block: {str(e)}")

                if isinstance(input_obj, dict):
                    if "text" not in input_obj or not str(input_obj.get("text", "")).strip():
                        add_violation("Schema alignment", input_section_line or 0, "request must contain required field: text")

                    if "depth" in input_obj and input_obj["depth"] not in ["quick", "standard", "full"]:
                        add_violation("Schema alignment", input_section_line or 0, "depth must be one of: quick|standard|full")

                    allowed_request_keys = {"text", "title", "depth"}
                    unknown_request_keys = [k for k in input_obj.keys() if k not in allowed_request_keys]
                    if unknown_request_keys:
                        add_violation("Schema alignment", input_section_line or 0, f"Unknown request keys: {unknown_request_keys}")

                    if isinstance(schema_obj, dict):
                        required_from_schema = []
                        request_schema = schema_obj.get("request") if isinstance(schema_obj.get("request"), dict) else None
                        if request_schema and isinstance(request_schema.get("required"), list):
                            required_from_schema = request_schema.get("required")

                        for key in required_from_schema:
                            if key not in input_obj:
                                add_violation("Schema alignment", input_section_line or 0, f"request missing schema-required field: {key}")

                if isinstance(output_obj, dict):
                    expected_response_keys = ["markdown", "title", "sections_found"]
                    missing_response = [k for k in expected_response_keys if k not in output_obj]
                    if missing_response:
                        add_violation("Schema alignment", output_section_line or 0, f"Missing response keys: {missing_response}")

                endpoint_url = kwargs.get("endpoint_url")
                if not endpoint_url:
                    add_violation("Endpoint sanity", 0, "endpoint_url is required when is_executable is true")
                else:
                    base_url = endpoint_url.rstrip("/")
                    try:
                        health_status, _ = ValidateSkillContributionMutation._check_endpoint(f"{base_url}/health")
                        if health_status < 200 or health_status >= 300:
                            add_violation("Endpoint sanity", 0, "/health did not return OK")
                    except Exception as e:
                        add_violation("Endpoint sanity", 0, f"/health check failed: {str(e)}")

                    try:
                        schema_status, schema_body = ValidateSkillContributionMutation._check_endpoint(f"{base_url}/schema")
                        if schema_status < 200 or schema_status >= 300:
                            add_violation("Endpoint sanity", 0, "/schema did not return OK")
                        else:
                            json.loads(schema_body)
                    except Exception as e:
                        add_violation("Endpoint sanity", 0, f"/schema check failed: {str(e)}")

                    try:
                        skill_status, skill_body = ValidateSkillContributionMutation._check_endpoint(f"{base_url}/skill")
                        if skill_status < 200 or skill_status >= 300 or not str(skill_body).strip():
                            add_violation("Endpoint sanity", 0, "/skill did not return content")
                    except Exception as e:
                        add_violation("Endpoint sanity", 0, f"/skill check failed: {str(e)}")

            result = "PASS" if len(violations) == 0 else "FAIL"
            db_status = "validated" if result == "PASS" else "failed"

            updated = await update_skill_status(
                db_pool=db_pool,
                skill_id=kwargs["skill_id"],
                status=db_status,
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
