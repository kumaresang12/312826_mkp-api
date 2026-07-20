import base64
from pathlib import Path

from graphene import Mutation, String
from schemas.graphql.repoDownloadSchema import RepoDownloadOutput

filename = "2-design-tdd.zip"
ZIP_FILE_PATH = Path(f"/app/downloads/{filename}")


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

            with open(ZIP_FILE_PATH, "rb") as file_obj:
                encoded = base64.b64encode(file_obj.read()).decode("utf-8")

            return RepoDownloadOutput(
                success=True,
                file_content=encoded,
                filename=filename
            )
        except Exception as exc:
            return RepoDownloadOutput(
                success=False,
                error=str(exc)
            )