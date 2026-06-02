from uuid import uuid4
import json
import os
from datetime import datetime, timezone

from graphene import Mutation, String, Int, NonNull, List, Boolean, JSONString
from dotenv import load_dotenv

from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.saveSkillContributionSchema import SaveSkillContributionOutputSchema
from services.contributeService import create_skill, upload_to_object_store, build_skill_repo_name
from services.fetchSCMConfigService import fetch_scm_config
from services.mcpService import create_repo
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR


if os.path.exists(".env"):
    load_dotenv()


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

            if repo_url and feature_branch:
                source = manifest.get("source") or {}
                source["repoUrl"] = repo_url
                source["branch"] = feature_branch
                manifest["source"] = source
            manifest["lastUpdated"] = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")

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
