from schemas.graphql.fetchDataHubContentSchema import StoredFileOutputSchema
from services.contributeService import fetch_from_object_store
import os
from dotenv import load_dotenv
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR

if os.path.exists(".env"):
    load_dotenv()

@require_roles_with_response(StoredFileOutputSchema, ADMIN, CONTRIBUTOR)
async def fetch_stored_file(root, info, **kwargs):
    try:
        file_path = kwargs.get("file_path")
        file_name = kwargs.get("file_name")

        if not file_path or not file_name:
            return StoredFileOutputSchema(
                status_code=400,
                status_message="file_path and file_name are required",
                data=None
            )

        response = await fetch_from_object_store(file_path,file_name)
        content = response.get("content")

        return StoredFileOutputSchema(
            status_code=response.get("status_code", 200),
            status_message=response.get("message", "Success"),
            data=content
        )

    except Exception as e:
        print(f"ERROR while fetching stored file: {str(e)}")
        return StoredFileOutputSchema(
            status_code=500,
            status_message="Failed to fetch file from datahub",
            data=None
        )


'''
query FetchDataHubFileContent {
    fetchDataHubFileContent(
        filePath: "<file_path>"
        fileName: "<file_name>"
    ) {
        statusCode
        statusMessage
        data
    }
}
'''