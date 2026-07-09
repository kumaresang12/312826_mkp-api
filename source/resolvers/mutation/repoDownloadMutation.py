import base64
import shutil
import uuid
from pathlib import Path
import git
from urllib.parse import urlparse

from graphene import Mutation, String
from schemas.graphql.repoDownloadSchema import RepoDownloadOutput
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from services.encryption.encryptionData import decrypt_key
from services.contributeService import build_skill_repo_name

BASE_DOWNLOAD_DIR = Path("/app/downloads")
# for local testing
# import os
# cwd = os.getcwd()
# o = cwd.replace("\\", "/")
# BASE_DOWNLOAD_DIR = Path(f"{o}/downloads")


class CloneAndDownloadRepo(Mutation):
    class Arguments:
        branch = String()
        skill_name = String(required=True)   # the skill to download

    Output = RepoDownloadOutput

    async def mutate(self, info, skill_name, branch=None):
        job_id = str(uuid.uuid4())
        job_dir = BASE_DOWNLOAD_DIR / job_id
        clone_dir = job_dir / "repo"

        # Fetch repo URL, organization and token from DB
        try:
            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                return RepoDownloadOutput(success=False, error=str(db_pool.error))

            query = """
                SELECT repo_url, organization, token_name
                FROM neump.scm_config
                WHERE scm_name = 'GitLab'
                LIMIT 1
            """

            async with db_pool.acquire() as conn:
                scm = await conn.fetchrow(query)

            if not scm:
                return RepoDownloadOutput(success=False, error="No GitLab SCM config found")

            repo_url = scm["repo_url"]
            token = None

            if scm["token_name"]:
                token, ok = decrypt_key(scm["token_name"])
                if not ok:
                    return RepoDownloadOutput(success=False, error="Token decryption failed")

        except Exception as e:
            return RepoDownloadOutput(success=False, error=f"Error fetching SCM config: {str(e)}")

        try:
            job_dir.mkdir(parents=True, exist_ok=True)

            # Generate the GitLab project name using the same transform used at creation
            repo = build_skill_repo_name(skill_name)
            if not repo:
                return RepoDownloadOutput(success=False, error="Invalid skill name")

            base = repo_url.rstrip("/")
            org = scm["organization"].strip("/")
            repo_name = repo.strip("/")
            
            full_url = f"{base}/{org}/{repo_name}.git"
            print(f"Cloning from URL: {full_url}")
            
            if token:
                parsed = urlparse(full_url)
                
                # Using 'oauth2' or 'gitlab-ci-token' as the username segment for GitLab
                auth_url = f"{parsed.scheme}://oauth2:{token}@{parsed.netloc}{parsed.path}"
            else:
                auth_url = full_url
            
            if branch:
                git.Git(str(job_dir)).clone(auth_url, str(clone_dir), branch=branch)
            else:
                git.Git(str(job_dir)).clone(auth_url, str(clone_dir))
            
            zip_path = shutil.make_archive(
                base_name=str(job_dir / "repo"), format="zip", root_dir=str(clone_dir),
            )
 

            with open(zip_path, "rb") as f:
                encoded = base64.b64encode(f.read()).decode("utf-8")

            return RepoDownloadOutput(success=True, file_content=encoded, filename="repository.zip")

        except Exception as exc:
            return RepoDownloadOutput(success=False, error=str(exc))

        finally:
            if job_dir.exists():
                shutil.rmtree(job_dir, ignore_errors=True)