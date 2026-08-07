import json

from services.contributeService import fetch_from_object_store
from services.auth.agent_contribution_authorization import check_roles_with_response
from services.auth.contibution_roles import CONTRIBUTOR, ADMIN
from schemas.graphql.fetchmanifestFromObjectStoreSchema import (
    FetchManifestFromObjectStoreResponseType,
)


@check_roles_with_response(
    FetchManifestFromObjectStoreResponseType,
    ADMIN,
    CONTRIBUTOR,
    unauthorized_kwargs={"data": None},
)
async def fetch_manifest_from_object_store(root, info, contribution_id: str):
    try:
        manifest_file = await fetch_from_object_store(
            file_path=f"contribution/agent/{contribution_id}/manifest/manifest.json",
            file_name="manifest.json",
        )

        if not manifest_file:
            return FetchManifestFromObjectStoreResponseType(
                status_code=404,
                status_message="The manifest file was not found.",
                data=None,
            )

        # The object-store response may be returned as a JSON string.
        if isinstance(manifest_file, str):
            manifest_file = json.loads(manifest_file)

        if not isinstance(manifest_file, dict):
            return FetchManifestFromObjectStoreResponseType(
                status_code=500,
                status_message="Invalid response received from object storage.",
                data=None,
            )

        manifest_content = manifest_file.get("content")

        if manifest_content is None:
            return FetchManifestFromObjectStoreResponseType(
                status_code=404,
                status_message="Manifest content was not found in the object-store response.",
                data=None,
            )

        return FetchManifestFromObjectStoreResponseType(
            status_code=200,
            status_message="Manifest file fetched successfully.",
            data=json.dumps(manifest_content),
        )

    except json.JSONDecodeError as error:
        return FetchManifestFromObjectStoreResponseType(
            status_code=500,
            status_message=f"Invalid JSON received from object storage: {str(error)}",
            data=None,
        )

    except Exception as error:
        return FetchManifestFromObjectStoreResponseType(
            status_code=500,
            status_message=f"Failed to fetch the manifest file: {str(error)}",
            data=None,
        )