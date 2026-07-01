from fastapi import APIRouter, HTTPException, BackgroundTasks
from fastapi.responses import FileResponse
from pydantic import BaseModel
from pathlib import Path
import shutil
import subprocess
import uuid

router = APIRouter()



BASE_DOWNLOAD_DIR = Path("/tmp/repo-downloads")


class RepoDownloadRequest(BaseModel):
    repo_url: str
    branch: str | None = None
    token: str | None = None


def cleanup_path(path: Path):
    if path.exists():
        shutil.rmtree(path, ignore_errors=True)


@router.post("/repo/download")
async def clone_zip_and_download(
    request: RepoDownloadRequest,
    background_tasks: BackgroundTasks,
):
    job_id = str(uuid.uuid4())
    job_dir = BASE_DOWNLOAD_DIR / job_id
    clone_dir = job_dir / "repo"

    try:
        job_dir.mkdir(parents=True, exist_ok=True)

        clone_url = request.repo_url

        clone_command = ["git", "clone"]

        if request.branch:
            clone_command.extend(["--branch", request.branch])

        clone_command.extend([clone_url, str(clone_dir)])

        result = subprocess.run(
            clone_command,
            capture_output=True,
            text=True,
            timeout=300,
        )

        if result.returncode != 0:
            raise HTTPException(
                status_code=500,
                detail=f"Git clone failed: {result.stderr}",
            )

        zip_base_path = job_dir / "repo"
        zip_path = shutil.make_archive(
            base_name=str(zip_base_path),
            format="zip",
            root_dir=str(clone_dir),
        )

        zip_file = Path(zip_path)

        if not zip_file.exists():
            raise HTTPException(
                status_code=500,
                detail="Zip file was not created",
            )

        background_tasks.add_task(cleanup_path, job_dir)

        return FileResponse(
            path=zip_file,
            media_type="application/zip",
            filename="repository.zip",
            headers={
                "Content-Disposition": 'attachment; filename="repository.zip"'
            },
        )

    except HTTPException:
        cleanup_path(job_dir)
        raise

    except Exception as exc:
        cleanup_path(job_dir)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to prepare repository zip: {str(exc)}",
        )