from graphene import Mutation, String, NonNull
from schemas.graphql.uploadCatalogPoliciesSchema import UploadCatalogPoliciesOutputSchema
from services.contributeService import upload_to_object_store, update_data_object_store
from services.manifestDetailsService import catalog_policies_manifest_update
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR
import json


class UploadCatalogPoliciesMutation(Mutation):
    class Arguments:
        contribution_id = NonNull(String)
        policy_type = NonNull(String)
        file_name = NonNull(String)
        content = NonNull(String)

    Output = UploadCatalogPoliciesOutputSchema

    @require_roles_with_response(UploadCatalogPoliciesOutputSchema, ADMIN, CONTRIBUTOR)
    async def mutate(self, info, **kwargs):
        try:
            contribution_id = kwargs["contribution_id"]
            policy_type = kwargs["policy_type"]
            file_name = kwargs["file_name"]
            content = kwargs["content"]

            file_path = f"contribution/agent/{contribution_id}/policies/{policy_type}/{file_name}"

            upload_response = await upload_to_object_store(
                content=content,
                file_name=file_name,
                file_path=file_path,
                content_type="text/plain"
            )

            payload = json.loads(upload_response[0]["text"])
            upload_status_code = payload.get("status_code")

            if int(upload_status_code) >= 400:
                return UploadCatalogPoliciesOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details="File upload failed",
                    upload_status="failed"
                )

            manifest_update_response = await update_data_object_store(
                file_path=f"contribution/agent/{contribution_id}/manifest/manifest.json",
                file_name="manifest.json",
                updates={
                    "file_path": file_path,
                    "policy_type": policy_type,
                    "file_name": file_name,
                },
                update_handler=catalog_policies_manifest_update,
            )

            manifest_update_payload = json.loads(manifest_update_response["upload_response"][0]["text"])
            manifest_update_status_code = manifest_update_payload.get("status_code")

            if int(manifest_update_status_code) >= 400:
                return UploadCatalogPoliciesOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details="Manifest update failed",
                    upload_status="failed"
                )

            return UploadCatalogPoliciesOutputSchema(
                status_code=200,
                status_message="Success",
                status_details="File uploaded and manifest updated successfully",
                upload_status="success"
            )

        except Exception as e:
            print(f"Error uploading documentation file: {str(e)}")
            return UploadCatalogPoliciesOutputSchema(
                status_code=500,
                status_message="Failed",
                status_details=str(e),
                upload_status="failed"
            )


'''
mutation uploadCatalogPolicies {
  uploadCatalogPolicies(
    contributionId: "<contribution_id>"
    policyType: "<policy_type>"
    fileName: "<file_name>"
    content: "<content>"
  ) {
    statusCode
    statusMessage
    statusDetails
    uploadStatus
  }
}
'''
 