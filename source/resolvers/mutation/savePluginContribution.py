from uuid import uuid4
import json
import os
from datetime import datetime, timezone

from graphene import Mutation, String, Int, NonNull, List, JSONString
from dotenv import load_dotenv

from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.savePluginContributionSchema import SavePluginContributionOutputSchema
from services.contributeService import (
    upload_to_object_store,
    build_skill_repo_name,
    get_scm_config_from_app_config,
    fetch_department_name,
    fetch_domain_names,
)
from services.mcpService import create_repo
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR


if os.path.exists(".env"):
    load_dotenv()


usage = {
    "rating": "4.8",
    "total_runs": "10",
}


def _deep_merge(base: dict, override: dict) -> dict:
    merged = dict(base)
    for key, value in (override or {}).items():
        if isinstance(merged.get(key), dict) and isinstance(value, dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _build_final_manifest(
    incoming_manifest: dict,
    payload: dict,
    plugin_type: str,
    repo_url: str | None,
    feature_branch: str | None,
    context_user: str,
    department_name: str,
    domain_names: list[str],
) -> dict:
    normalized_incoming = incoming_manifest if isinstance(incoming_manifest, dict) else {}
    now_iso = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    manifest_usage = normalized_incoming.get("usage") if isinstance(normalized_incoming.get("usage"), dict) else usage

    contribution_type = "PlatformSpecific" if plugin_type == "platform_specific" else "Generic"

    category = normalized_incoming.get("category")
    if not isinstance(category, list):
        category = []

    default_manifest = {
        "assetType": "Plugin",
        "contributionType": contribution_type,
        "stepName": payload.get("name") or "",
        "description": payload.get("description") or "",
        "version": payload.get("version") or "",
        "publisher": payload.get("publisher") or context_user,
        "provider": payload.get("provider") or "",
        "license": payload.get("license") or "",
        "domain": domain_names,
        "department": department_name,
        "capabilities": payload.get("capabilities") or [],
        "integration": payload.get("integrations") or [],
        "usage": manifest_usage,
        "category": category,
        "source": {
            "repo_url": repo_url or "",
            "branch": feature_branch or "",
        },
        "lastUpdated": now_iso,
        "lastUpdatedBy": context_user,
    }

    merged_manifest = _deep_merge(default_manifest, normalized_incoming)

    merged_manifest["contributionType"] = contribution_type
    merged_manifest["stepName"] = merged_manifest.get("stepName") or payload.get("name") or ""
    merged_manifest["description"] = merged_manifest.get("description") or payload.get("description") or ""
    merged_manifest["version"] = merged_manifest.get("version") or payload.get("version") or ""
    merged_manifest["publisher"] = merged_manifest.get("publisher") or payload.get("publisher") or context_user
    merged_manifest["provider"] = merged_manifest.get("provider") or payload.get("provider") or ""
    merged_manifest["assetType"] = "Plugin"
    merged_manifest["lastUpdated"] = now_iso
    merged_manifest["lastUpdatedBy"] = context_user

    source = merged_manifest.get("source") if isinstance(merged_manifest.get("source"), dict) else {}
    source["repo_url"] = repo_url or ""
    source["branch"] = feature_branch or ""
    merged_manifest["source"] = source

    if isinstance(merged_manifest.get("source"), dict):
        merged_manifest["source"].pop("repoUrl", None)

    merged_manifest.pop("last_updated", None)
    merged_manifest.pop("last_updated_by", None)

    if not isinstance(merged_manifest.get("usage"), dict):
        merged_manifest["usage"] = manifest_usage

    if not isinstance(merged_manifest.get("domain"), list):
        merged_manifest["domain"] = domain_names

    if not isinstance(merged_manifest.get("capabilities"), list):
        merged_manifest["capabilities"] = payload.get("capabilities") or []

    if not isinstance(merged_manifest.get("integration"), list):
        merged_manifest["integration"] = payload.get("integrations") or []

    return merged_manifest


async def _create_plugin(db_pool, **data):
    query = """
        INSERT INTO neump.plugin (
            contribution_id, name, description, type, version, publisher, provider, license,
            domain, department, capabilities, integrations, published, active, status,
            repo_url, branch, merge_ref, catalog, catalog_data, usage, created_by, updated_by
        )
        VALUES (
            $1,$2,$3,$4,$5,$6,$7,$8,$9,$10,
            $11,$12,$13,$14,$15,$16,$17,$18,
            $19,$20,$21::jsonb,$22,$23
        )
        RETURNING id
    """

    try:
        values = (
            data.get("contribution_id"), data.get("name"), data.get("description"), data.get("plugin_type"),
            data.get("version"), data.get("publisher") or data.get("created_by"), data.get("provider"), data.get("license"),
            data.get("domain"), data.get("department"), data.get("capabilities"), data.get("integrations"),
            False, True, "submitted", data.get("repo_url"), data.get("branch"), "",
            data.get("catalog", []), data.get("catalog_data", []), json.dumps(data["usage"]),
            data.get("created_by"), data.get("updated_by") or data.get("created_by"),
        )

        async with db_pool.acquire() as conn:
            plugin_id = await conn.fetchval(query, *values)

        return True, plugin_id, None

    except Exception as e:
        if getattr(e, "sqlstate", None) == "23505":
            return False, None, "Plugin name already exists"

        if "Plugin name" in str(e) and "already exists" in str(e):
            return False, None, "Plugin name already exists"

        return False, None, str(e)


class SavePluginContributionMutation(Mutation):
    class Arguments:
        plugin_type = NonNull(String)
        name = NonNull(String)
        description = String()
        version = NonNull(String)
        license = String()
        provider = String()
        department = Int()
        domain = List(Int)
        capabilities = List(String)
        integrations = List(String)
        catalog = List(Int)
        catalog_data = List(Int)
        manifest = NonNull(JSONString)

    Output = SavePluginContributionOutputSchema

    @require_roles_with_response(
        SavePluginContributionOutputSchema,
        ADMIN, CONTRIBUTOR,
        unauthorized_kwargs={
            "status_details": "Unauthorized",
            "contribution_id": None,
            "plugin_id": None,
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
                return SavePluginContributionOutputSchema(
                    status_code=401,
                    status_message="Failed",
                    status_details="Unable to resolve user from request context",
                    contribution_id=None,
                    plugin_id=None,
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

            plugin_type = (kwargs.get("plugin_type") or "generic").strip().lower()
            if plugin_type not in {"generic", "platform_specific"}:
                return SavePluginContributionOutputSchema(
                    status_code=400,
                    status_message="Failed",
                    status_details="plugin_type must be either 'generic' or 'platform_specific'",
                    contribution_id=None,
                    plugin_id=None,
                    repo_url=None,
                    branch=None,
                    final_manifest=None,
                )
            repo_url = None
            feature_branch = None

            scm = await get_scm_config_from_app_config(db_pool)

            base_url = scm["repo_url"]
            organization = scm["organization"]
            token_name = scm["token_name"]

            mcp_servers = {
                "MCP_STORE": {
                    "url": f"{os.getenv('SCM_MCP_URL')}",
                    "transport": "streamable_http",
                }
            }

            scm_type = scm.get("scm_type")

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
                    repo_error_message = "Repository for this plugin name already exists. Please use a different plugin name."

                return SavePluginContributionOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details=repo_error_message,
                    contribution_id=None,
                    plugin_id=None,
                    repo_url=None,
                    branch=None,
                    final_manifest=None,
                )

            repo_url = repo_details["data"]["repo"].get("url")
            feature_branch = repo_details["data"]["repo"].get("feature_branch")

            if not repo_url or not feature_branch:
                return SavePluginContributionOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details="Repository URL or feature branch missing from repository creation response",
                    contribution_id=None,
                    plugin_id=None,
                    repo_url=None,
                    branch=None,
                    final_manifest=None,
                )

            manifest = kwargs.get("manifest", {})
            if isinstance(manifest, str):
                manifest = json.loads(manifest)

            contribution_id = uuid4()

            data = {
                **kwargs,
                "plugin_type": plugin_type,
                "contribution_id": contribution_id,
                "repo_url": repo_url,
                "branch": feature_branch,
                "usage": manifest.get("usage") if isinstance(manifest, dict) and isinstance(manifest.get("usage"), dict) else usage,
            }

            created, plugin_id, reason = await _create_plugin(
                db_pool=db_pool,
                **data,
            )

            if not created or not plugin_id:
                return SavePluginContributionOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details=reason or "Contribution submission failed",
                    contribution_id=None,
                    plugin_id=None,
                    repo_url=None,
                    branch=None,
                    final_manifest=None,
                )

            department_name = await fetch_department_name(db_pool, kwargs.get("department"))
            domain_names = await fetch_domain_names(db_pool, kwargs.get("domain") or [])

            manifest = _build_final_manifest(
                incoming_manifest=manifest,
                payload=kwargs,
                plugin_type=plugin_type,
                repo_url=repo_url,
                feature_branch=feature_branch,
                context_user=context_user,
                department_name=department_name,
                domain_names=domain_names,
            )

            tool_response = await upload_to_object_store(
                content=manifest,
                file_name="manifest.json",
                file_path=f"contribution/plugin/{contribution_id}/manifest/manifest.json",
            )

            payload = json.loads(tool_response[0]["text"])
            upload_status_code = payload.get("status_code")

            if int(upload_status_code) >= 400:
                return SavePluginContributionOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details="Manifest upload failed",
                    contribution_id=None,
                    plugin_id=None,
                    repo_url=None,
                    branch=None,
                    final_manifest=None,
                )

            return SavePluginContributionOutputSchema(
                status_code=200,
                status_message="Success",
                status_details="Plugin contribution submitted successfully",
                contribution_id=str(contribution_id),
                plugin_id=plugin_id,
                repo_url=repo_url,
                branch=feature_branch,
                final_manifest=manifest,
            )

        except Exception as e:
            print(f"Error creating plugin contribution: {str(e)}")
            return SavePluginContributionOutputSchema(
                status_code=500,
                status_message="Failed",
                status_details=str(e),
                contribution_id=None,
                plugin_id=None,
                repo_url=None,
                branch=None,
                final_manifest=None,
            )


'''
mutation savePluginContribution {
    savePluginContribution(
        pluginType: "generic"
        name: "sample-plugin"
        description: "Plugin contribution"
        version: "1.0.0"
        license: "MIT"
        provider: "OpenAI"
        department: 1
        domain: [1, 2]
        capabilities: ["Text Processing", "Validation"]
        integrations: ["Agent Hub"]
        catalog: [1]
        catalogData: [10]
        manifest: "{\"assetType\":\"Plugin\",\"version\":\"1.0.0\"}"
    ) {
        statusCode
        statusMessage
        statusDetails
        contributionId
        pluginId
        repoUrl
        branch
        finalManifest
    }
}
'''
