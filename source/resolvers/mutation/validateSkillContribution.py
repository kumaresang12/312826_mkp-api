import base64
import io
import json
import os
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import urlparse

from dotenv import load_dotenv
from graphene import Mutation, Int, NonNull, String, Boolean
from langchain_mcp_adapters.client import MultiServerMCPClient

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

            temp_dir = Path(tempfile.mkdtemp(prefix="skill_validation_"))

            try:
                workspace = await clone_repo(
                    repo_url=kwargs["repo_url"],
                    token=token_name.strip(),
                    agent_name=skill_name,
                    base_dir=temp_dir,
                    contribution_id=contribution_id,
                    branch=kwargs["branch"],
                    scm_type=scm_type,
                    mcp_servers=mcp_servers,
                )
            except Exception as e:
                add_violation("Repository", 0, f"Failed to download/extract repository: {str(e)}")
                workspace = None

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
