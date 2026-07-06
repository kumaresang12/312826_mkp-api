import base64
import shutil
import subprocess
import uuid
from pathlib import Path
from urllib.parse import urlparse, urlunparse

from graphene import Mutation, String
from schemas.graphql.repoDownloadSchema import RepoDownloadOutput
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from services.encryption.encryptionData import decrypt_key

BASE_DOWNLOAD_DIR = Path("/app/downloads")
# for local testing
# import os
# cwd = os.getcwd()
# o = cwd.replace("\\", "/")
# BASE_DOWNLOAD_DIR = Path(f"{o}/downloads")


class CloneAndDownloadRepo(Mutation):
    class Arguments:
        branch = String()

    Output = RepoDownloadOutput

    async def mutate(self, info, branch=None):
        job_id = str(uuid.uuid4())
        job_dir = BASE_DOWNLOAD_DIR / job_id
        clone_dir = job_dir / "repo"

        # Fetch repo URL and token from DB
        try:
            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                return RepoDownloadOutput(success=False, error=str(db_pool.error))

            query = """
                SELECT repo_url, token_name
                FROM neump.scm_config
                WHERE LOWER(scm_name) = 'gitlab'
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

            # Embed token into URL for private repo authentication
            if token:
                parsed = urlparse(repo_url)
                repo_url = urlunparse(parsed._replace(
                    netloc=f"oauth2:{token}@{parsed.hostname}"
                ))

            clone_command = ["git", "clone"]
            if branch:
                clone_command.extend(["--branch", branch])
            clone_command.extend([repo_url, str(clone_dir)])

            result = subprocess.run(
                clone_command,
                capture_output=True,
                text=True,
                timeout=300
            )

            if result.returncode != 0:
                return RepoDownloadOutput(success=False, error=f"Git clone failed: {result.stderr}")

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