from schemas.graphql.fetchDataHubContentSchema import (StoredFileOutputSchema,StoredFileContent,ComplianceCheck)
from services.contributeService import fetch_from_object_store
import os
from dotenv import load_dotenv
if os.path.exists(".env"):
    load_dotenv()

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

        checks = [
            ComplianceCheck(
                name=check.get("name"),
                status=check.get("status"),
                details=check.get("details", {})
            )
            for check in content.get("checks", [])
        ]

        return StoredFileOutputSchema(
            statusCode=response.get("status_code", 200),
            statusMessage=response.get("message", "Success"),
            data=StoredFileContent(
                name=content.get("name"),
                status=content.get("status"),
                summary=content.get("summary"),
                checks=checks
            )
        )

    except Exception as e:
        print(f"ERROR while fetching stored file: {str(e)}")
        return StoredFileOutputSchema(
            statusCode=500,
            statusMessage="Failed to fetch file from datahub",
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
        data {
            name
            status
            summary
            checks {
                name
                status
                details
            }
        }
    }
}
'''