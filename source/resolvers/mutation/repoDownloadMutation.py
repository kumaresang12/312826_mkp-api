import base64
import shutil
import uuid
from pathlib import Path
import git
from urllib.parse import urlparse
 
from graphene import Mutation, String
from schemas.graphql.repoDownloadSchema import RepoDownloadOutput
from connector.database.postgresConnector import get_db_pool
from services.appConfigServicegraphql import get_config_by_type_and_name
 
BASE_DOWNLOAD_DIR = Path("/app/downloads")
 
 
class CloneAndDownloadRepo(Mutation):
    class Arguments:
        repo_url = String(required=True)   # full repo URL of the skill/plugin
        branch = String()                  # optional; defaults to the repo's default branch
 
    Output = RepoDownloadOutput
 
    async def mutate(self, info, repo_url, branch=None):
        job_id = str(uuid.uuid4())
        clone_dir = BASE_DOWNLOAD_DIR / job_id
 
        # Fetch SCM base URL, organization and token from DB (token still needed for auth)
        try:
            pool = await get_db_pool()
 
            data = await get_config_by_type_and_name(pool, "SCM", "GITLAB")
 
            if not data:
                return RepoDownloadOutput(success=False, error="No GitLab SCM config found")
 
            config_data = data.get("config_data") or {}
            secret_data = data.get("secret_data") or {}
 
            scm_base = (config_data.get("repo_url") or "").rstrip("/")
            org = (config_data.get("organization") or "").strip("/")
            token = secret_data.get("token")
 
            if not token:
                return RepoDownloadOutput(success=False, error="Token not found in secret data")
 
        except Exception as e:
            return RepoDownloadOutput(success=False, error=f"Error fetching SCM config: {str(e)}")
 
        try:
            # Normalize the incoming URL and ensure it ends with .git
            clean_url = (repo_url or "").strip()
            if not clean_url:
                return RepoDownloadOutput(success=False, error="repo_url is required")
            if not clean_url.endswith(".git"):
                clean_url = f"{clean_url.rstrip('/')}.git"
 
            # Security guard: only allow repos under the configured GitLab base + org,
            # so the stored token is never sent to an arbitrary host (SSRF / token leak).
            allowed_prefix = f"{scm_base}/{org}/" if org else f"{scm_base}/"
            if not clean_url.startswith(allowed_prefix):
                return RepoDownloadOutput(success=False, error="repo_url is not allowed")
 
            clone_dir.mkdir(parents=True, exist_ok=True)
 
            print(f"Cloning from URL: {clean_url}")
 
            parsed = urlparse(clean_url)
            # 'oauth2' username segment is used for GitLab token auth
            auth_url = f"{parsed.scheme}://oauth2:{token}@{parsed.netloc}{parsed.path}"
 
            if branch:
                git.Git(str(clone_dir)).clone(auth_url, branch=branch)
            else:
                git.Git(str(clone_dir)).clone(auth_url)
 
            zip_path = shutil.make_archive(
                base_name=str(clone_dir), format="zip", root_dir=str(clone_dir),
            )
 
            with open(zip_path, "rb") as f:
                encoded = base64.b64encode(f.read()).decode("utf-8")
 
            return RepoDownloadOutput(success=True, file_content=encoded, filename="repository.zip")
 
        except Exception as exc:
            return RepoDownloadOutput(success=False, error=str(exc))
 
        finally:
            if clone_dir.exists():
                shutil.rmtree(clone_dir, ignore_errors=True)