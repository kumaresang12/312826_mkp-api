import graphene
from graphene import Mutation, String, Boolean

from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.saveCustomRuntimeContributionSchema import SaveCustomRuntimeContributionResponseSchema
from services.contributeService import (
    fetch_from_object_store,
    fetch_validator_status_by_contribution,
    update_agent_runtime_and_status_by_contribution_id,
    _normalize_manifest_payload,
)
from services.customRunDeployContribution import uninstall_helm
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR

class SaveCustomRuntimeContributionMutation(Mutation):
    class Arguments:
        contribution_id = String(required=True)
        namespace = String(required=True)
        has_ui = Boolean(required=True)

    Output = SaveCustomRuntimeContributionResponseSchema

    @require_roles_with_response(SaveCustomRuntimeContributionResponseSchema, ADMIN, CONTRIBUTOR)
    async def mutate(self, info, **kwargs):
        try:
            contribution_id = kwargs["contribution_id"]
            namespace = kwargs["namespace"]
            has_ui = kwargs["has_ui"]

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

            service_endpoint = (
                manifest.get("deployment", {}).get("service_endpoint", {})
                if isinstance(manifest, dict)
                else {}
            )
            base_url = service_endpoint.get("base_url") if isinstance(service_endpoint, dict) else None
            protocol = service_endpoint.get("protocol") if isinstance(service_endpoint, dict) else None

            agent_endpoint = None
            if isinstance(base_url, str) and base_url.strip():
                agent_endpoint = base_url.strip()
                if isinstance(protocol, str) and protocol.strip() and "://" not in agent_endpoint:
                    agent_endpoint = f"{protocol.strip()}://{agent_endpoint}"

            validator_rows = await fetch_validator_status_by_contribution(db_pool, contribution_id)
            agent_name = (validator_rows[0]["name"] if validator_rows else None) or runtime_name

            if not runtime_name:
                return SaveCustomRuntimeContributionResponseSchema(
                    status_code=404,
                    status_message="runtime_name not found in manifest runtime block",
                    save_runtime_status="failed",
                )

            uninstall_result = await uninstall_helm(
                agent_name=agent_name,
                namespace=namespace,
            )

            if (uninstall_result or {}).get("status_code", 500) >= 400:
                return SaveCustomRuntimeContributionResponseSchema(
                    status_code=(uninstall_result or {}).get("status_code", 500),
                    status_message=(uninstall_result or {}).get("status_message", "Helm uninstall failed"),
                    save_runtime_status="failed",
                )

            updated = await update_agent_runtime_and_status_by_contribution_id(
                db_pool=db_pool,
                contribution_id=contribution_id,
                runtime_name=runtime_name,
                agent_endpoint=agent_endpoint,
                has_ui=has_ui,
            )

            if not updated:
                return SaveCustomRuntimeContributionResponseSchema(
                    status_code=404,
                    status_message="No matching contribution found in agent table",
                    save_runtime_status="failed",
                )

            return SaveCustomRuntimeContributionResponseSchema(
                status_code=200,
                status_message="Runtime configuration saved successfully",
                save_runtime_status="success",
            )

        except Exception as e:
            print(str(e))
            return SaveCustomRuntimeContributionResponseSchema(
                status_code=500,
                status_message="Failed to save custom runtime contribution",
                save_runtime_status="failed",
            )


'''
mutation SaveCustomRuntimeContribution {
    saveCustomRuntimeContribution(
        contributionId: <contribution_id>
        namespace: "<namespace>"
        hasUi: <has_ui>
    ) {
        statusCode
        statusMessage
        saveRuntimeStatus
    }
}
'''