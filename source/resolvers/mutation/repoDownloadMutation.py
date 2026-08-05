import base64
import shutil
import uuid
from pathlib import Path
import git
from urllib.parse import urlparse

from graphene import Mutation, String
from schemas.graphql.repoDownloadSchema import RepoDownloadOutput
from connector.database.postgresConnector import get_db_pool
from services.contributeService import build_contribution_repo_name
from services.appConfigServicegraphql import get_config_by_type_and_name

BASE_DOWNLOAD_DIR = Path("/app/downloads")

class CloneAndDownloadRepo(Mutation):
    class Arguments:
        branch = String()
        skill_name = String(required=True)   # the skill/plugin to download
        asset_type = String()   # "plugin" to download a plugin repo, defaults to skill
        asset_id = String()
        repository_url = String()  # accepted but unused; URL is built from skill_name + SCM config

    Output = RepoDownloadOutput

    async def mutate(self, info, skill_name, branch=None, asset_type=None, asset_id=None):
        job_id = str(uuid.uuid4())
        clone_dir = BASE_DOWNLOAD_DIR / job_id

        # Fetch repo URL, organization and token from DB
        try:
            pool = await get_db_pool()

            data = await get_config_by_type_and_name(
                    pool,
                    "SCM",
                    "GITLAB"
                )

            if not data:
                return RepoDownloadOutput(success=False, error="No GitLab SCM config found")

            repo_url = data["config_data"]["repo_url"]
            token = None

            if data["secret_data"]:
                token = data['secret_data']["token"]
                if not token:
                    return RepoDownloadOutput(success=False, error="Token not found in secret data")

        except Exception as e:
            return RepoDownloadOutput(success=False, error=f"Error fetching SCM config: {str(e)}")

        try:
            clone_dir.mkdir(parents=True, exist_ok=True)

            # Use the repo_url stored at contribution time; fall back to name construction
            stored_repo_url = None
            if asset_id:
                db_table = "neump.plugin" if (asset_type or "skill").strip().lower() == "plugin" else "neump.skill"
                async with pool.acquire() as conn:
                    stored_repo_url = await conn.fetchval(
                        f"SELECT repo_url FROM {db_table} WHERE asset_id = $1", asset_id
                    )

            if stored_repo_url:
                full_url = stored_repo_url.rstrip("/").removesuffix(".git") + ".git"
            else:
                if asset_type and asset_type.strip().lower() == "plugin":
                    repo = build_contribution_repo_name(skill_name, "plugin")
                else:
                    repo = build_contribution_repo_name(skill_name, "skill")
                if not repo:
                    return RepoDownloadOutput(success=False, error="Invalid skill or plugin name")
                base = repo_url.rstrip("/")
                org = data["config_data"]["organization"].strip("/")
                full_url = f"{base}/{org}/{repo.strip('/')}.git"

            print(f"Cloning from URL: {full_url}")

            if token:
                parsed = urlparse(full_url)
                
                # Using 'oauth2' or 'gitlab-ci-token' as the username segment for GitLab
                auth_url = f"{parsed.scheme}://oauth2:{token}@{parsed.netloc}{parsed.path}"
            else:
                auth_url = full_url
            
            if branch:
                git.Git(str(clone_dir)).clone(auth_url,branch=branch)
            else:
                git.Git(str(clone_dir)).clone(auth_url)
            
            zip_path = shutil.make_archive(
                base_name=str(clone_dir), format="zip", root_dir=str(clone_dir),
            )
 

            with open(zip_path, "rb") as f:
                encoded = base64.b64encode(f.read()).decode("utf-8")

            if asset_id:
                table = "neump.plugin" if (asset_type or "").strip().lower() == "plugin" else "neump.skill"
                try:
                    async with pool.acquire() as conn:
                        await conn.execute(
                            f"UPDATE {table} SET download_count = COALESCE(download_count, 0) + 1 WHERE asset_id = $1",
                            asset_id
                        )
                except Exception as inc_err:
                    print(f"WARNING: failed to increment download_count: {inc_err}")

            return RepoDownloadOutput(success=True, file_content=encoded, filename="repository.zip")

        except Exception as exc:
            return RepoDownloadOutput(success=False, error=str(exc))

        finally:
            if clone_dir.exists():
                shutil.rmtree(clone_dir, ignore_errors=True)
