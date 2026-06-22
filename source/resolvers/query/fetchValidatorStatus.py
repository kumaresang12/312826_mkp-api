from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchValidatorStatusSchema import FetchValidatorStatusOutputSchema, ValidatorContributionModel, ValidatorStatusModel
from services.contributeService import fetch_validator_status_by_contribution
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR

@require_roles_with_response(FetchValidatorStatusOutputSchema, ADMIN, CONTRIBUTOR)
async def fetch_validator_status(root, info, **kwargs):
    try:
        contribution_id = kwargs.get("contribution_id")

        if not contribution_id:
            return FetchValidatorStatusOutputSchema(
                status_code=400,
                status_message="contribution_id is required",
                data=None
            )

        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))

        rows = await fetch_validator_status_by_contribution(
            db_pool,
            contribution_id
        )

        if not rows:
            return FetchValidatorStatusOutputSchema(
                status_code=404,
                status_message="No records found",
                data=None
            )

        # Agent details (same for all rows)
        agent_id = rows[0]["agent_id"]
        name = rows[0]["name"]
        branch = rows[0]["branch"]

        validators = []

        for row in rows:
            if row["validation_id"] is not None:
                validators.append(
                    ValidatorStatusModel(
                        validation_id=row["validation_id"],
                        validator_id=row["validator_id"],
                        validator_name=row["validator_name"],
                        validator_status=row["validator_status"],
                        updated_at=row["updated_at"]
                    )
                )

        return FetchValidatorStatusOutputSchema(
            status_code=200,
            status_message="Success",
            data=ValidatorContributionModel(
                agent_id=agent_id,
                name=name,
                branch=branch,
                validators=validators
            )
        )

    except Exception as e:
        print(f"ERROR while Fetching Validator Status: {str(e)}")
        return FetchValidatorStatusOutputSchema(
            status_code=500,
            status_message="Failed",
            data=None
        )

    except Exception as e:
        print(f"ERROR while Fetching Validator Status: {str(e)}")
        return FetchValidatorStatusOutputSchema(
            status_code=500,
            status_message="Failed",
            data=None
        )
    

'''
query FetchValidatorStatus {
    fetchValidatorStatus(contributionId: "<contribution_id>") {
        statusCode
        statusMessage
        data {
            agentId
            name
            branch
            validators {
                validationId
                validatorId
                validatorName
                validatorStatus
                updatedAt
            }
        }
    }
}
'''