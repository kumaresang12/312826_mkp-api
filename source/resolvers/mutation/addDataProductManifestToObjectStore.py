from graphene import Mutation, NonNull, JSONString, String, Int

from schemas.graphql.addDataProductManifestToObjectStoreSchema import (
    AddDataProductManifestToObjectStoreOutputSchema,
)
from services.contributeService import upload_to_object_store
from services.auth.agent_contribution_authorization import check_roles_with_response
from services.auth.contibution_roles import CONTRIBUTOR, ADMIN


class AddDataProductManifestToObjectStore(Mutation):
    class Arguments:
        manifest = NonNull(JSONString)
        contribution_id = NonNull(String)
        data_product_id = NonNull(Int)
        asset_type = NonNull(String)

    Output = AddDataProductManifestToObjectStoreOutputSchema

    @check_roles_with_response(
        AddDataProductManifestToObjectStoreOutputSchema,
        ADMIN,
        CONTRIBUTOR,
        unauthorized_kwargs={
            "status_details": "User not authorized to perform the action",
            "contribution_id": None,
            "data_product_id": None,
            "final_manifest": None,
        },
    )
    async def mutate(self, info, **kwargs):
        try:
            manifest = kwargs.get("manifest", {})
            contribution_id = kwargs.get("contribution_id", "")
            data_product_id = kwargs.get("data_product_id", 0)
            asset_type = (kwargs.get("asset_type") or "").strip().lower()

            allowed_asset_types = {"dataproduct"}

            if asset_type not in allowed_asset_types:
                return AddDataProductManifestToObjectStoreOutputSchema(
                    status_code=400,
                    status_message="Failed",
                    status_details="Invalid asset type. Only dataproduct is allowed.",
                    contribution_id=None,
                    data_product_id=None,
                    final_manifest=None,
                )

            file_path = (
                f"contribution/{asset_type}/{contribution_id}/manifest/manifest.json"
            )

            tool_response = await upload_to_object_store(
                content=manifest,
                file_name="manifest.json",
                file_path=file_path,
            )

            if not tool_response:
                return AddDataProductManifestToObjectStoreOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details="Manifest upload failed",
                    contribution_id=None,
                    data_product_id=None,
                    final_manifest=None,
                )

            return AddDataProductManifestToObjectStoreOutputSchema(
                status_code=200,
                status_message="Success",
                status_details="Data product manifest uploaded successfully",
                contribution_id=str(contribution_id),
                data_product_id=data_product_id,
                final_manifest=manifest,
            )

        except Exception as e:
            print(f"Error uploading data product manifest: {str(e)}")
            return AddDataProductManifestToObjectStoreOutputSchema(
                status_code=500,
                status_message="Failed",
                status_details=str(e),
                contribution_id=None,
                data_product_id=None,
                final_manifest=None,
            )
