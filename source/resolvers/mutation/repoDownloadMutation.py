import base64
import shutil
import subprocess
import uuid
from pathlib import Path

from graphene import Mutation, String
from schemas.graphql.repoDownloadSchema import RepoDownloadOutput

BASE_DOWNLOAD_DIR = Path("/tmp/repo-downloads")

class CloneAndDownloadRepo(Mutation):
    class Arguments:
        repo_url = String(required=True)
        branch = String()

    Output = RepoDownloadOutput

    async def mutate(self, info, repo_url, branch=None):
        job_id = str(uuid.uuid4())
        job_dir = BASE_DOWNLOAD_DIR / job_id
        clone_dir = job_dir / "repo"

        try:
            job_dir.mkdir(parents=True, exist_ok=True)

            clone_command = ["git", "clone"]
            if branch:
                clone_command.extend(["--branch", branch])
            clone_command.extend([repo_url, str(clone_dir)])

            result = subprocess.run(
                clone_command, capture_output=True, text=True, timeout=300,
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