import os

from graphene import Mutation, Int

from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.activateDataProductContributionSchema import (
    ActivateDataProductContributionResponseSchema,
)
from services.dataProductContributionService import (
    activate_data_product_contribution,
    fetch_data_product_details,
)
from services.contributeService import fetch_from_object_store
from services.createAgentEmbeddingsService import create_agent_embeddings
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, REVIEWER


class ActivateDataProductContributionMutation(Mutation):
    class Arguments:
        data_product_id = Int(required=True)

    Output = ActivateDataProductContributionResponseSchema

    @require_roles_with_response(
        ActivateDataProductContributionResponseSchema,
        ADMIN,
        REVIEWER,
    )
    async def mutate(self, info, **kwargs):
        try:
            user = info.context.get("user") if info and info.context else {}
            updated_by = (
                user.get("username")
                or ((user.get("email") or "").split("@")[0] if isinstance(user, dict) else None)
            ) if isinstance(user, dict) else None

            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            data_product_id = kwargs["data_product_id"]

            data_product = await fetch_data_product_details(
                db_pool,
                data_product_id,
            )

            if not data_product:
                return ActivateDataProductContributionResponseSchema(
                    status_code=404,
                    status_message="Data product contribution not found",
                )

            current_status = (data_product.get("status") or "").strip().lower()
            is_active = bool(data_product.get("active"))

            if current_status != "approved" or not is_active:
                return ActivateDataProductContributionResponseSchema(
                    status_code=400,
                    status_message="Data product contribution can be activated only when status is approved and active is true",
                )

            contribution_id = str(data_product.get("contribution_id"))

            file_path = (
                f"contribution/dataproduct/{contribution_id}/manifest/manifest.json"
            )

            manifest_raw = await fetch_from_object_store(
                file_path=file_path,
                file_name="manifest.json",
            )

            updated = await activate_data_product_contribution(
                db_pool,
                data_product_id,
                updated_by=updated_by,
            )

            if not updated:
                return ActivateDataProductContributionResponseSchema(
                    status_code=500,
                    status_message="Failed to activate data product contribution",
                )

            if os.getenv("SERVER_MODE") == "production":
                await create_agent_embeddings(
                    {
                        "asset_id": data_product.get("asset_id")
                        or f"dataproduct_{data_product_id}",
                        "manifest": manifest_raw,
                    }
                )

            return ActivateDataProductContributionResponseSchema(
                status_code=200,
                status_message="Data product contribution activated successfully",
            )

        except Exception:
            return ActivateDataProductContributionResponseSchema(
                status_code=500,
                status_message="Failed to activate data product contribution",
            )
