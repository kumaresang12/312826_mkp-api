from uuid import uuid4
import json
import base64
import os
from datetime import datetime, timezone

from graphene import Mutation, String, Int, NonNull, List, Boolean, JSONString
from dotenv import load_dotenv

from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.saveSkillContributionSchema import SaveSkillContributionOutputSchema
from services.contributeService import create_skill, upload_to_object_store, build_skill_repo_name, create_secret_in_store
from services.fetchSCMConfigService import fetch_scm_config
from services.mcpService import create_repo
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR


if os.path.exists(".env"):
    load_dotenv()


def _deep_merge(base: dict, override: dict) -> dict:
    merged = dict(base)
    for key, value in (override or {}).items():
        if isinstance(merged.get(key), dict) and isinstance(value, dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _default_skill_connection() -> dict:
    return {
        "skill_type": "",
        "endpoints": [
            {"invoke": "", "url": "", "method": ""},
            {"discovery": "", "url": "", "method": ""},
            {"health": "", "url": "", "method": ""},
        ],
        "request_protocol": "",
        "authentication": {
            "type": "",
            "options": {
                "bearer": {"header": "Authorization", "prefix": "Bearer", "token_env": ""},
                "api_key": {"header": "X-API-Key", "key_env": ""},
                "basic": {"username_env": "", "password_env": ""},
                "oauth2": {"token_endpoint": "", "client_id_env": "", "client_secret_env": "", "scopes": []},
                "none": {},
            },
        },
        "request_headers": [{"key": "", "value": ""}],
        "configuration": {
            "settings": {
                "connection_timeout": 0,
                "request_timeout": 0,
                "retry_attempts": 0,
                "retry_delay": 0,
                "cache_enabled": False,
                "max_connections": 0,
            }
        },
    }


def _default_input_schema() -> dict:
    return {
        "type": "object",
        "required_properties": [],
        "properties": {},
    }


def _default_output_schema() -> dict:
    return {
        "type": "object",
        "properties": {},
    }


async def _fetch_department_name(db_pool, department_id: int | None) -> str:
    if not department_id:
        return ""

    async with db_pool.acquire() as connection:
        row = await connection.fetchrow(
            """
            SELECT department_name
            FROM neump.department
            WHERE department_id = $1
            LIMIT 1
            """,
            department_id,
        )

    return (row["department_name"] if row and row.get("department_name") else "")


async def _fetch_domain_names(db_pool, domain_ids: list[int] | None) -> list[str]:
    if not domain_ids:
        return []

    async with db_pool.acquire() as connection:
        rows = await connection.fetch(
            """
            SELECT domain_name
            FROM neump.domain
            WHERE domain_id = ANY($1::int[])
            ORDER BY domain_id
            """,
            domain_ids,
        )

    return [row["domain_name"] for row in rows if row and row.get("domain_name")]


def _normalize_usage(usage_payload):
    if usage_payload is None:
        return {"rating": "", "total_runs": 0}

    if isinstance(usage_payload, str):
        try:
            usage_payload = json.loads(usage_payload)
        except Exception:
            return {"rating": "", "total_runs": 0}

    if not isinstance(usage_payload, dict):
        return {"rating": "", "total_runs": 0}

    return {
        "rating": usage_payload.get("rating", ""),
        "total_runs": usage_payload.get("total_runs", 0),
    }


def _build_final_manifest(
    incoming_manifest: dict,
    payload: dict,
    skill_type: str,
    repo_url: str | None,
    feature_branch: str | None,
    context_user: str,
    department_name: str,
    domain_names: list[str],
) -> dict:
    normalized_incoming = incoming_manifest if isinstance(incoming_manifest, dict) else {}
    now_iso = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")

    is_deployed = skill_type == "deployed"
    contribution_type = "Deployed" if is_deployed else "SourceCode"

    category = normalized_incoming.get("category")
    if not isinstance(category, list):
        category = []

    source_section = {
        "repo_url": "",
        "branch": "",
    }
    if not is_deployed:
        source_section["repo_url"] = repo_url or ""
        source_section["branch"] = feature_branch or ""

    default_manifest = {
        "assetType": "Skill",
        "contributionType": contribution_type,
        "stepName": payload.get("name") or "",
        "description": payload.get("description") or "",
        "version": payload.get("version") or "",
        "publisher": payload.get("publisher") or context_user,
        "license": payload.get("license") or "",
        "domain": domain_names,
        "department": department_name,
        "capabilities": payload.get("capabilities") or [],
        "isExecutable": bool(payload.get("executable")) if payload.get("executable") is not None else is_deployed,
        "integration": payload.get("integrations") or [],
        "usage": _normalize_usage(payload.get("usage")),
        "category": category,
        "skill_connection": _default_skill_connection(),
        "input_schema": _default_input_schema(),
        "output_schema": _default_output_schema(),
        "source": source_section,
        "last_updated": now_iso,
        "last_updated_by": context_user,
    }

    merged_manifest = _deep_merge(default_manifest, normalized_incoming)

    merged_manifest["contributionType"] = contribution_type
    merged_manifest["stepName"] = merged_manifest.get("stepName") or payload.get("name") or ""
    merged_manifest["description"] = merged_manifest.get("description") or payload.get("description") or ""
    merged_manifest["version"] = merged_manifest.get("version") or payload.get("version") or ""
    merged_manifest["publisher"] = merged_manifest.get("publisher") or payload.get("publisher") or context_user
    merged_manifest["assetType"] = "Skill"
    merged_manifest["isExecutable"] = is_deployed if payload.get("executable") is None else bool(payload.get("executable"))
    merged_manifest["last_updated"] = now_iso
    merged_manifest["last_updated_by"] = context_user

    if is_deployed:
        merged_manifest["source"] = {
            "repo_url": "",
            "branch": "",
        }
    else:
        source = merged_manifest.get("source") if isinstance(merged_manifest.get("source"), dict) else {}
        source["repo_url"] = repo_url or ""
        source["branch"] = feature_branch or ""
        merged_manifest["source"] = source

    if isinstance(merged_manifest.get("source"), dict):
        merged_manifest["source"].pop("repoUrl", None)

    merged_manifest.pop("lastUpdated", None)

    if not isinstance(merged_manifest.get("skill_connection"), dict):
        merged_manifest["skill_connection"] = _default_skill_connection()
    else:
        merged_manifest["skill_connection"] = _deep_merge(_default_skill_connection(), merged_manifest["skill_connection"])

    if not isinstance(merged_manifest.get("input_schema"), dict):
        merged_manifest["input_schema"] = _default_input_schema()
    else:
        merged_manifest["input_schema"] = _deep_merge(_default_input_schema(), merged_manifest["input_schema"])

    if not isinstance(merged_manifest.get("output_schema"), dict):
        merged_manifest["output_schema"] = _default_output_schema()
    else:
        merged_manifest["output_schema"] = _deep_merge(_default_output_schema(), merged_manifest["output_schema"])

    if not isinstance(merged_manifest.get("domain"), list):
        merged_manifest["domain"] = domain_names

    if not isinstance(merged_manifest.get("capabilities"), list):
        merged_manifest["capabilities"] = payload.get("capabilities") or []

    if not isinstance(merged_manifest.get("integration"), list):
        merged_manifest["integration"] = payload.get("integrations") or []

    return merged_manifest


class SaveSkillContributionMutation(Mutation):
    class Arguments:
        skill_type = NonNull(String)
        name = NonNull(String)
        description = String()
        version = NonNull(String)
        license = String()
        executable = Boolean()
        department = Int()
        domain = List(Int)
        capabilities = List(String)
        integrations = List(String)
        runtime = String()
        catalog = List(Int)
        catalog_data = List(Int)
        usage = JSONString()
        manifest = NonNull(JSONString)
        auth_details = String()
        request_headers = String()

    Output = SaveSkillContributionOutputSchema

    @require_roles_with_response(
        SaveSkillContributionOutputSchema,
        ADMIN, CONTRIBUTOR,
        unauthorized_kwargs={
            "status_details": "Unauthorized",
            "contribution_id": None,
            "skill_id": None,
            "repo_url": None,
            "branch": None,
            "final_manifest": None,
        },
    )
    async def mutate(self, info, **kwargs):
        try:
            user = info.context.get("user") if info and info.context else {}
            context_user = (
                user.get("username")
                or ((user.get("email") or "").split("@")[0] if isinstance(user, dict) else None)
            ) if isinstance(user, dict) else None

            if not context_user:
                return SaveSkillContributionOutputSchema(
                    status_code=401,
                    status_message="Failed",
                    status_details="Unable to resolve user from request context",
                    contribution_id=None,
                    skill_id=None,
                    repo_url=None,
                    branch=None,
                    final_manifest=None,
                )

            kwargs["created_by"] = context_user
            kwargs["updated_by"] = context_user
            kwargs["publisher"] = context_user

            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            skill_type = (kwargs.get("skill_type") or "source_code").strip().lower()
            if kwargs.get("executable") is None:
                kwargs["executable"] = skill_type == "deployed"
            repo_url = None
            feature_branch = None

            if skill_type != "deployed":
                scm_details = await fetch_scm_config()
                scm = scm_details[0]

                base_url = scm.repo_url
                organization = scm.organization
                token_name = scm.token_name

                mcp_servers = {
                    "MCP_STORE": {
                        "url": f"{os.getenv('SCM_MCP_URL')}",
                        "transport": "streamable_http",
                    }
                }

                scm_type = {
                    "GitHub Enterprise": "github",
                    "GitLab": "gitlab",
                }.get(scm.scm_name)

                repo_details = await create_repo(
                    base_url=base_url,
                    org_name=organization,
                    repo_name=build_skill_repo_name(kwargs["name"]),
                    admin_token=token_name.strip(),
                    collaborator_username=kwargs["created_by"],
                    visibility="private",
                    description="Initial commit",
                    mcp_servers=mcp_servers,
                    scm_type=scm_type,
                )

                if (
                    not repo_details
                    or repo_details.get("status") == "error"
                    or not repo_details.get("data")
                    or not repo_details["data"].get("repo")
                ):
                    repo_error_message = (
                        repo_details.get("message", "Repository creation failed") if repo_details else "Repository creation failed"
                    )
                    if "Name has already been taken" in str(repo_error_message):
                        repo_error_message = "Repository for this skill name already exists. Please use a different skill name."

                    return SaveSkillContributionOutputSchema(
                        status_code=500,
                        status_message="Failed",
                        status_details=repo_error_message,
                        contribution_id=None,
                        skill_id=None,
                        repo_url=None,
                        branch=None,
                        final_manifest=None,
                    )

                repo_url = repo_details["data"]["repo"].get("url")
                feature_branch = repo_details["data"]["repo"].get("feature_branch")

                if not repo_url or not feature_branch:
                    return SaveSkillContributionOutputSchema(
                        status_code=500,
                        status_message="Failed",
                        status_details="Repository URL or feature branch missing from repository creation response",
                        contribution_id=None,
                        skill_id=None,
                        repo_url=None,
                        branch=None,
                        final_manifest=None,
                    )

            contribution_id = uuid4()

            data = {
                **kwargs,
                "skill_type": skill_type,
                "contribution_id": contribution_id,
                "repo_url": repo_url,
                "branch": feature_branch,
            }

            created, skill_id, reason = await create_skill(
                db_pool=db_pool,
                **data,
            )

            if not created or not skill_id:
                return SaveSkillContributionOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details=reason or "Contribution submission failed",
                    contribution_id=None,
                    skill_id=None,
                    repo_url=None,
                    branch=None,
                    final_manifest=None,
                )

            manifest = kwargs.get("manifest", {})
            if isinstance(manifest, str):
                manifest = json.loads(manifest)

            department_name = await _fetch_department_name(db_pool, kwargs.get("department"))
            domain_names = await _fetch_domain_names(db_pool, kwargs.get("domain") or [])

            manifest = _build_final_manifest(
                incoming_manifest=manifest,
                payload=kwargs,
                skill_type=skill_type,
                repo_url=repo_url,
                feature_branch=feature_branch,
                context_user=context_user,
                department_name=department_name,
                domain_names=domain_names,
            )

            auth_details = kwargs.get("auth_details")
            if isinstance(auth_details, str):
                auth_details = auth_details.strip()
                auth_details = json.loads(base64.b64decode(auth_details).decode("utf-8")) if auth_details else None

            request_headers = kwargs.get("request_headers")
            if isinstance(request_headers, str):
                request_headers = request_headers.strip()
                request_headers = json.loads(base64.b64decode(request_headers).decode("utf-8")) if request_headers else None

            has_auth_details = isinstance(auth_details, dict) and len(auth_details) > 0
            has_request_headers = isinstance(request_headers, list) and len(request_headers) > 0

            if has_auth_details:
                secret_name = f"skill-{contribution_id}"
                secret_response = await create_secret_in_store(
                    name=secret_name,
                    key_pairs=auth_details,
                )

                secret_payload = json.loads(secret_response[0]["text"])
                secret_status_code = secret_payload.get("status_code")
                if int(secret_status_code) >= 400:
                    return SaveSkillContributionOutputSchema(
                        status_code=500,
                        status_message="Failed",
                        status_details=secret_payload.get("message") or "Secret creation failed",
                        contribution_id=None,
                        skill_id=None,
                        repo_url=None,
                        branch=None,
                        final_manifest=None,
                    )

                skill_connection = manifest.setdefault("skill_connection", {})
                authentication = skill_connection.setdefault("authentication", {})
                authentication["vault_reference"] = secret_name

            if has_request_headers:
                header_secret_name = f"skill-{contribution_id}-request-headers"
                header_secret_response = await create_secret_in_store(
                    name=header_secret_name,
                    key_pairs={"request_headers": json.dumps(request_headers)},
                )

                header_secret_payload = json.loads(header_secret_response[0]["text"])
                header_secret_status_code = header_secret_payload.get("status_code")
                if int(header_secret_status_code) >= 400:
                    return SaveSkillContributionOutputSchema(
                        status_code=500,
                        status_message="Failed",
                        status_details=header_secret_payload.get("message") or "Request headers secret creation failed",
                        contribution_id=None,
                        skill_id=None,
                        repo_url=None,
                        branch=None,
                        final_manifest=None,
                    )

                skill_connection = manifest.setdefault("skill_connection", {})
                skill_connection["request_headers_vault_reference"] = header_secret_name

            tool_response = await upload_to_object_store(
                content=manifest,
                file_name="manifest.json",
                file_path=f"contribution/skill/{contribution_id}/manifest/manifest.json",
            )

            payload = json.loads(tool_response[0]["text"])
            upload_status_code = payload.get("status_code")

            if int(upload_status_code) >= 400:
                return SaveSkillContributionOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details="Manifest upload failed",
                    contribution_id=None,
                    skill_id=None,
                    repo_url=None,
                    branch=None,
                    final_manifest=None,
                )

            return SaveSkillContributionOutputSchema(
                status_code=200,
                status_message="Success",
                status_details="Skill contribution submitted successfully",
                contribution_id=str(contribution_id),
                skill_id=skill_id,
                repo_url=repo_url,
                branch=feature_branch,
                final_manifest=manifest,
            )

        except Exception as e:
            print(f"Error creating skill contribution: {str(e)}")
            return SaveSkillContributionOutputSchema(
                status_code=500,
                status_message="Failed",
                status_details=str(e),
                contribution_id=None,
                skill_id=None,
                repo_url=None,
                branch=None,
                final_manifest=None,
            )


'''
mutation saveSkillContribution {
    saveSkillContribution(
        skillType: "source_code"
        name: "plan-text-normalizer"
        description: "Skill contribution"
        version: "1.0.0"
        department: 1
        domain: [1, 2]
        capabilities: ["Skill Discovery", "Schema Contract"]
        integrations: ["API Generation Agent"]
        catalog: [1]
        catalogData: [10]
        usage: "{\"rating\":\"4.8\",\"total_runs\":\"10\"}"
        manifest: "<manifest json>"
        authDetails: "<auth_details_encoded_string>"
    ) {
        statusCode
        statusMessage
        statusDetails
        contributionId
        skillId
        repoUrl
        branch
        finalManifest
    }
}
'''
