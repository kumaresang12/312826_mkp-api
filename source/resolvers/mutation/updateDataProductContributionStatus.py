from graphene import Mutation, Int, NonNull, String

from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.updateDataProductContributionStatusSchema import (
    UpdateDataProductContributionStatusOutputSchema,
)
from services.dataProductContributionService import (
    fetch_data_product_details,
    update_data_product_status,
)
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, REVIEWER


class UpdateDataProductContributionStatusMutation(Mutation):
    class Arguments:
        data_product_id = NonNull(Int)
        status = NonNull(String)

    Output = UpdateDataProductContributionStatusOutputSchema

    @require_roles_with_response(
        UpdateDataProductContributionStatusOutputSchema,
        ADMIN,
        REVIEWER,
        unauthorized_kwargs={
            "status_details": "Unauthorized",
            "data_product_id": None,
            "contribution_status": None,
        },
    )
    async def mutate(self, info, **kwargs):
        try:
            user = info.context.get("user") if info and info.context else {}
            updated_by = (
                user.get("username")
                or ((user.get("email") or "").split("@")[0] if isinstance(user, dict) else None)
            ) if isinstance(user, dict) else None

            data_product_id = kwargs["data_product_id"]
            status = (kwargs.get("status") or "").strip().lower()

            allowed_statuses = {
                "in_review",
                "approved",
                "rejected",
                "needs_changes",
            }

            if status not in allowed_statuses:
                return UpdateDataProductContributionStatusOutputSchema(
                    status_code=400,
                    status_message="Failed",
                    status_details="Invalid status. Allowed values are: in_review, approved, rejected, needs_changes",
                    data_product_id=data_product_id,
                    contribution_status=None,
                )

            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            data_product = await fetch_data_product_details(
                db_pool,
                data_product_id,
            )

            if not data_product:
                return UpdateDataProductContributionStatusOutputSchema(
                    status_code=404,
                    status_message="Failed",
                    status_details="Data product contribution not found",
                    data_product_id=data_product_id,
                    contribution_status=None,
                )

            updated = await update_data_product_status(
                db_pool=db_pool,
                data_product_id=data_product_id,
                status=status,
                updated_by=updated_by,
            )

            if not updated:
                return UpdateDataProductContributionStatusOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details="Data product contribution status update failed",
                    data_product_id=data_product_id,
                    contribution_status=None,
                )

            return UpdateDataProductContributionStatusOutputSchema(
                status_code=200,
                status_message="Success",
                status_details="Data product contribution status updated successfully",
                data_product_id=data_product_id,
                contribution_status=status,
            )

        except Exception as e:
            print(f"Error updating data product contribution status: {str(e)}")
            return UpdateDataProductContributionStatusOutputSchema(
                status_code=500,
                status_message="Failed",
                status_details=str(e),
                data_product_id=None,
                contribution_status=None,
            )
