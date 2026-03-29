import graphene
from graphene import Mutation, String

from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.saveCustomRuntimeContributionSchema import SaveCustomRuntimeContributionResponseSchema
from services.contributeService import (
    fetch_from_object_store,
    update_agent_runtime_and_status_by_contribution_id,
    _normalize_manifest_payload,
)

class SaveCustomRuntimeContributionMutation(Mutation):
    class Arguments:
        contribution_id = String(required=True)

    Output = SaveCustomRuntimeContributionResponseSchema

    async def mutate(self, info, **kwargs):
        try:
            contribution_id = kwargs["contribution_id"]

            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            file_path = f"contribution/agent/{contribution_id}/manifest/manifest.json"
            manifest_raw = await fetch_from_object_store(file_path=file_path, file_name="manifest.json")
            manifest = _normalize_manifest_payload(manifest_raw)

            runtime_name = (
                manifest.get("runtime", {}).get("runtime_name")
                if isinstance(manifest, dict)
                else None
            )

            agent_endpoint = (
                manifest.get("deployment", {})
                .get("service_endpoint", {})
                .get("base_url")
                if isinstance(manifest, dict)
                else None
            )

            if not runtime_name:
                return SaveCustomRuntimeContributionResponseSchema(
                    status_code=404,
                    status_message="runtime_name not found in manifest runtime block",
                    runtime_name=None,
                )

            updated = await update_agent_runtime_and_status_by_contribution_id(
                db_pool=db_pool,
                contribution_id=contribution_id,
                runtime_name=runtime_name,
                agent_endpoint=agent_endpoint,
            )

            if not updated:
                return SaveCustomRuntimeContributionResponseSchema(
                    status_code=404,
                    status_message="No matching contribution found in agent table",
                    runtime_name=runtime_name,
                )

            return SaveCustomRuntimeContributionResponseSchema(
                status_code=200,
                status_message="Runtime and status updated successfully",
                runtime_name=runtime_name,
            )

        except Exception as e:
            print(str(e))
            return SaveCustomRuntimeContributionResponseSchema(
                status_code=500,
                status_message="Failed to save custom runtime contribution",
                runtime_name=None,
            )


'''
mutation SaveCustomRuntimeContribution {
    saveCustomRuntimeContribution(contributionId: <contribution_id>) {
        statusCode
        statusMessage
        runtimeName
    }
}
'''