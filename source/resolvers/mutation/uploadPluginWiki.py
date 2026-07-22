import json

from graphene import Mutation, NonNull, String

from schemas.graphql.uploadPluginWikiSchema import UploadPluginWikiOutputSchema
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR
from services.auth.contribution_authorization import require_roles_with_response
from services.contributeService import upload_to_object_store, update_data_object_store
from services.manifestDetailsService import wiki_manifest_update


class UploadPluginWiki(Mutation):
    class Arguments:
        contribution_id = NonNull(String)
        content = NonNull(String)

    Output = UploadPluginWikiOutputSchema

    @require_roles_with_response(UploadPluginWikiOutputSchema, ADMIN, CONTRIBUTOR)
    async def mutate(self, info, **kwargs):
        try:
            contribution_id = kwargs["contribution_id"]
            content = kwargs["content"]
            file_name = "wiki.txt"

            file_path = f"contribution/plugin/{contribution_id}/policies/documentation/wiki.txt"

            upload_response = await upload_to_object_store(
                content=content,
                file_name=file_name,
                file_path=file_path,
                content_type="text/plain",
            )

            payload = json.loads(upload_response[0]["text"])
            upload_status_code = payload.get("status_code")

            if int(upload_status_code) >= 400:
                return UploadPluginWikiOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details="Wiki upload failed",
                    upload_status="failed",
                )

            manifest_update_response = await update_data_object_store(
                file_path=f"contribution/plugin/{contribution_id}/manifest/manifest.json",
                file_name="manifest.json",
                updates={
                    "file_path": file_path,
                },
                update_handler=wiki_manifest_update,
            )

            manifest_update_payload = json.loads(manifest_update_response["upload_response"][0]["text"])
            manifest_update_status_code = manifest_update_payload.get("status_code")

            if int(manifest_update_status_code) >= 400:
                return UploadPluginWikiOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details="Manifest update failed",
                    upload_status="failed",
                )

            return UploadPluginWikiOutputSchema(
                status_code=200,
                status_message="Success",
                status_details="Wiki uploaded successfully",
                upload_status="success",
            )

        except Exception as e:
            print(f"Error uploading plugin wiki: {str(e)}")
            return UploadPluginWikiOutputSchema(
                status_code=500,
                status_message="Failed",
                status_details=str(e),
                upload_status="failed",
            )


'''
mutation uploadPluginWiki {
  uploadPluginWiki(
    contributionId: "<contribution_id>"
    content: "<content>"
  ) {
    statusCode
    statusMessage
    statusDetails
    uploadStatus
  }
}
'''
