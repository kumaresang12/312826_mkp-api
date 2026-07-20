from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchDataProductContributionsSchema import (
    FetchDataProductContributionsOutputSchema,
    DataProductContributionItemModel,
)
from services.dataProductService import fetch_data_products_for_contributions
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR, REVIEWER


@require_roles_with_response(
    FetchDataProductContributionsOutputSchema,
    ADMIN,
    CONTRIBUTOR,
    REVIEWER,
)
async def fetch_data_product_contributions(root, info, **kwargs):
    try:
        user = info.context.get("user")

        name = kwargs.get("name")
        departments = kwargs.get("departments")
        statuses = kwargs.get("statuses")

        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))

        rows = await fetch_data_products_for_contributions(
            db_pool,
            user,
            name,
            departments,
            statuses,
        )

        if not rows:
            return FetchDataProductContributionsOutputSchema(
                status_code=200,
                status_message="Success",
                data=[],
            )

        contributions = [
            DataProductContributionItemModel(
                id=row["id"],
                contribution_id=row.get("contribution_id"),
                asset_id=row["asset_id"],
                name=row["name"],
                description=row.get("description"),
                data_product_type=row["data_product_type"],
                version=row["version"],
                publisher=row["publisher"],
                domain=row.get("domain"),
                department=row["department"],
                department_name=row["department_name"],
                published=row["published"],
                contribution_status=row["contribution_status"],
                catalog=row.get("catalog"),
                catalog_data=row.get("catalog_data"),
                usage=row.get("usage"),
                duration=row["duration"],
                enabled_for_user=row["enabled_for_user"],
            )
            for row in rows
        ]

        return FetchDataProductContributionsOutputSchema(
            status_code=200,
            status_message="Success",
            data=contributions,
        )

    except Exception as e:
        print(f"ERROR while Fetching Data Product Contributions: {str(e)}")
        return FetchDataProductContributionsOutputSchema(
            status_code=500,
            status_message="Failed",
            data=[],
        )


'''
query FetchDataProductContributions {
    fetchDataProductContribution(
        name: "<name_pattern>"
        departments: ["<dept_1>", "<dept_2>"]
        statuses: ["submitted", "in_review", "approved", "rejected"]
    ) {
        statusCode
        statusMessage
        data {
            id
            contributionId
            assetId
            name
            description
            dataProductType
            version
            publisher
            domain
            department
            departmentName
            published
            contributionStatus
            catalog
            catalogData
            usage
            duration
            enabledForUser
        }
    }
}
'''
