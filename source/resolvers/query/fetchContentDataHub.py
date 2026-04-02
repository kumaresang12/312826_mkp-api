from schemas.graphql.fetchDataHubContentSchema import StoredFileOutputSchema
from services.contributeService import fetch_from_object_store
from services.languageTranslationService import get_agents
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
        
        data_to_translate = [{"content": content}] if content else []
        
        lang = kwargs.get("lang", "en-English")
        translating_fields = ["content"]
        translated_data = await get_agents(data_to_translate, lang, translating_fields)

        return StoredFileOutputSchema(
            statusCode=response.get("status_code", 200),
            statusMessage=response.get("message", "Success"),
            data=translated_data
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
        data
    }
}
'''