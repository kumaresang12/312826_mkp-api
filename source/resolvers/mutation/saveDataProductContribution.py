from uuid import uuid4
import os

from graphene import Mutation, String, Int, NonNull, List, JSONString
from dotenv import load_dotenv

from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.saveDataProductContributionSchema import SaveDataProductContributionOutputSchema
from services.dataProductService import create_data_product
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR


if os.path.exists(".env"):
    load_dotenv()


class SaveDataProductContributionMutation(Mutation):
    class Arguments:
        type = NonNull(String)
        name = NonNull(String)
        description = NonNull(String)
        version = NonNull(String)
        department = NonNull(Int)
        catalog = NonNull(List(NonNull(Int)))
        catalog_data = NonNull(List(NonNull(Int)))
        domain = List(Int)
        usage = JSONString()

    Output = SaveDataProductContributionOutputSchema

    @require_roles_with_response(
        SaveDataProductContributionOutputSchema,
        ADMIN,
        CONTRIBUTOR,
        unauthorized_kwargs={
            "status_details": "Unauthorized",
            "contribution_id": None,
            "data_product_id": None,
        },
    )
    async def mutate(self, info, **kwargs):
        try:
            user = info.context.get("user") if info and info.context else {}
            context_user = (
                user.get("username")
                or ((user.get("email") or "").split("@")[0] if isinstance(user, dict) else None)
            ) if isinstance(user, dict) else None

            if not context_user:
                return SaveDataProductContributionOutputSchema(
                    status_code=401,
                    status_message="Failed",
                    status_details="Unable to resolve user from request context",
                    contribution_id=None,
                    data_product_id=None,
                )

            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            contribution_id = uuid4()

            kwargs["contribution_id"] = contribution_id
            kwargs["publisher"] = context_user
            kwargs["updated_by"] = context_user

            created, data_product_id, reason = await create_data_product(
                db_pool=db_pool,
                **kwargs,
            )

            if not created or not data_product_id:
                return SaveDataProductContributionOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details=reason or "Data product contribution submission failed",
                    contribution_id=None,
                    data_product_id=None,
                )

            return SaveDataProductContributionOutputSchema(
                status_code=200,
                status_message="Success",
                status_details="Data product contribution submitted successfully",
                contribution_id=str(contribution_id),
                data_product_id=data_product_id,
            )

        except Exception as e:
            print(f"Error creating data product contribution: {str(e)}")
            return SaveDataProductContributionOutputSchema(
                status_code=500,
                status_message="Failed",
                status_details=str(e),
                contribution_id=None,
                data_product_id=None,
            )


'''
mutation SaveDataProductContribution {
    saveDataProductContribution(
        type: "internal"
        name: "sales-data-product"
        description: "Sales dataset for Q1 reporting"
        version: "1.0.0"
        department: 1
        catalog: [1, 2]
        catalogData: [10, 11]
    ) {
        statusCode
        statusMessage
        statusDetails
        contributionId
        dataProductId
    }
}
'''
