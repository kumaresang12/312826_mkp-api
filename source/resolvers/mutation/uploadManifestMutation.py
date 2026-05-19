from graphene import Mutation, String
from graphene_file_upload.scalars import Upload
from schemas.graphql.uploadManifestSchema import UploadManifestOutput
from services.uploadManifestService import ManifestService
from services.auth.agent_contribution_authorization import check_roles_with_response
from services.auth.contibution_roles import ADMIN,  CONTRIBUTOR

class UploadManifestMutation(Mutation):

    class Arguments:
        file = Upload(required=True)
        k8s_version = String(required=False)
        analyze = String(required=False)
        output_manifest_analysis = String(required=False)
        replace_placeholders = String(required=False)
        repo_url = String(required=True)  

    Output = UploadManifestOutput

    @check_roles_with_response(UploadManifestOutput, ADMIN, CONTRIBUTOR, unauthorized_kwargs={"data":"User not authorized to perform the action"})
    async def mutate(self, info, **kwargs):
        try:
            service = ManifestService()

            result = await service.process_manifest(
                file=kwargs.get("file"),
                k8s_version=kwargs.get("k8s_version", "latest"),
                analyze=kwargs.get("analyze", "true"),
                output_manifest_analysis=kwargs.get("output_manifest_analysis", "true"),
                replace_placeholders=kwargs.get("replace_placeholders", "true"),
                repo_url=kwargs.get("repo_url")  
            )

            return UploadManifestOutput(
                status_code=200,
                status_message="success",
                data=result
            )

        except Exception as e:
            print(f"error: {str(e)}")

            return UploadManifestOutput(
                status_code=500,
                status_message="failed",
                data="An unexpected error occurred while processing the manifest."
            )