from graphene import Mutation, NonNull, JSONString, String, Int

from schemas.graphql.addManifestAndConfigToObjectStoreOutputSchema import (
    AddManifestAndConfigToObjectStoreOutputSchema
)

from services.contributeService import upload_to_object_store
from services.auth.agent_contribution_authorization import check_roles_with_response
from services.auth.contibution_roles import CONTRIBUTOR, ADMIN


class AddManifestAndConfigToObjectStore(Mutation):
    class Arguments:
        manifest = NonNull(JSONString)
        config = NonNull(JSONString)
        contribution_id = NonNull(String)
        agent_id = NonNull(Int)

    Output = AddManifestAndConfigToObjectStoreOutputSchema

    @check_roles_with_response(
        AddManifestAndConfigToObjectStoreOutputSchema,
        ADMIN,
        CONTRIBUTOR,
        unauthorized_kwargs={
            "status_details": "User not authorized to perform the action",
            "contribution_id": None,
            "agent_id": None,
            "final_manifest": None,
            "final_config": None
        }
    )
    async def mutate(self, info, **kwargs):
        try:
            manifest = kwargs.get("manifest", {})
            config = kwargs.get("config", {})
            contribution_id = kwargs.get("contribution_id", "")
            agent_id = kwargs.get("agent_id", 0)

            
            manifest_response = await upload_to_object_store(
                content=manifest,
                file_name="manifest.json",
                file_path=f"contribution/agent/{contribution_id}/manifest/manifest.json"
            )

            if not manifest_response:
                return AddManifestAndConfigToObjectStoreOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details="Manifest upload failed",
                    contribution_id=None,
                    agent_id=None,
                    final_manifest=None,
                    final_config=None
                )

            
            config_response = await upload_to_object_store(
                content=config,
                file_name="config.json",
                file_path=f"contribution/agent/{contribution_id}/config/config.json"
            )

            if not config_response:
                return AddManifestAndConfigToObjectStoreOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details="Config upload failed",
                    contribution_id=None,
                    agent_id=None,
                    final_manifest=None,
                    final_config=None
                )

            return AddManifestAndConfigToObjectStoreOutputSchema(
                status_code=200,
                status_message="Success",
                status_details="Manifest and config uploaded successfully",
                contribution_id=str(contribution_id),
                agent_id=agent_id,
                final_manifest=manifest,
                final_config=config
            )

        except Exception as e:
            return AddManifestAndConfigToObjectStoreOutputSchema(
                status_code=500,
                status_message="Failed",
                status_details=str(e),
                contribution_id=None,
                agent_id=None,
                final_manifest=None,
                final_config=None
            )
