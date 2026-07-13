from graphene import Mutation, NonNull, JSONString, String, Int
from schemas.graphql.addManifestToObjectStoreOutputSchema import AddManifestToObjectStoreOutputSchema
from services.contributeService import upload_to_object_store

from services.auth.agent_contribution_authorization import check_roles_with_response
from services.auth.contibution_roles import CONTRIBUTOR, ADMIN

class AddManifestToObjectStore(Mutation):
    class Arguments:
        manifest = NonNull(JSONString)
        contribution_id = NonNull(String)
        agent_id = NonNull(Int)
        
    Output = AddManifestToObjectStoreOutputSchema

    @check_roles_with_response(AddManifestToObjectStoreOutputSchema, ADMIN, CONTRIBUTOR, unauthorized_kwargs={"status_details":"User not authorized to perform the action", "contribution_id":None, "agent_id":None, "final_manifest":None})
    async def mutate(self, info, **kwargs):

        try:
            manifest = kwargs.get("manifest", {})
            contribution_id = kwargs.get("contribution_id", "")
            agent_id = kwargs.get("agent_id", 0)
            tool_response =  await upload_to_object_store(
                    content=manifest, 
                    file_name="manifest.json", 
                    file_path= f"contribution/agent/{contribution_id}/manifest/manifest.json"
                )

            if not tool_response:
                return AddManifestToObjectStoreOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details="Manifest upload failed",
                    contribution_id=None,
                    agent_id=None,
                    final_manifest=None
                )

            return AddManifestToObjectStoreOutputSchema(
                status_code=200,
                status_message="Success",
                status_details=f"Contribution submitted successfully",
                contribution_id=str(contribution_id),
                agent_id=agent_id,
                final_manifest=manifest
            )

        except Exception as e:
            print(f"Error creating contribution: {str(e)}")
            return AddManifestToObjectStoreOutputSchema(
                status_code=500,
                status_message="Failed",
                status_details=str(e),
                contribution_id=None,
                agent_id=None,                
                final_manifest=None
            )