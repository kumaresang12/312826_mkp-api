import base64
import json
from services.contributeService import fetch_from_object_store
from services.auth.agent_contribution_authorization import check_roles_with_response
from services.auth.contibution_roles import CONTRIBUTOR, ADMIN
from schemas.graphql.fetchmanifestFromObjectStoreSchema import FetchManifestFromObjectStoreResponseType

@check_roles_with_response(FetchManifestFromObjectStoreResponseType, ADMIN, CONTRIBUTOR, unauthorized_kwargs={"data":""})
async def fetch_manifest_from_object_store(root, info, contribution_id:str):

    try:
        manifest_file = await fetch_from_object_store(
            file_path= f"contribution/agent/{contribution_id}/manifest/manifest.json",
            file_name="manifest.json", 
        )
        print("The manifest file is", manifest_file)
        if not manifest_file:
            return FetchManifestFromObjectStoreResponseType(
                status_code=400,
                status_message = "The manifest file not found.",
                data =None
            )
        # json_string = json.dumps(manifest_file)
        # encoded_manifest = base64.b64encode(json_string.encode("utf-8")).decode("utf-8")
        return FetchManifestFromObjectStoreResponseType(
                status_code=200,
                status_message = "Manifest file fetched successfully.",
                data =manifest_file
            )
    except Exception as e:
        return FetchManifestFromObjectStoreResponseType(
                status_code=500,
                status_message = f"Failed to fetch the manifest file - {str(e)}",
                data =None
            )
        