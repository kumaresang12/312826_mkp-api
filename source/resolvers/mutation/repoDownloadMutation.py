import base64
from pathlib import Path
import shutil

from graphene import Mutation, String
from schemas.graphql.repoDownloadSchema import RepoDownloadOutput

ZIP_FILE_PATH = Path("/app/downloads/2-design-tdd")


class CloneAndDownloadRepo(Mutation):
    class Arguments:
        branch = String()
        skill_name = String(required=True)

    Output = RepoDownloadOutput

    async def mutate(self, info, skill_name, branch=None):
        try:
            if not ZIP_FILE_PATH.exists():
                return RepoDownloadOutput(
                    success=False,
                    error=f"ZIP file not found at {ZIP_FILE_PATH}"
                )

            zip_path = shutil.make_archive(
                base_name=str(ZIP_FILE_PATH), format="zip", root_dir=str(ZIP_FILE_PATH)
            )
 

            with open(zip_path, "rb") as f:
                encoded = base64.b64encode(f.read()).decode("utf-8")


            return RepoDownloadOutput(
                success=True,
                file_content=encoded,
                filename="2-design-tdd.zip"
            )
        
        except Exception as exc:
            return RepoDownloadOutput(
                success=False,
                error=str(exc)
            )