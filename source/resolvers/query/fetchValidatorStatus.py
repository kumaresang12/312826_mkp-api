from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchValidatorStatusSchema import FetchValidatorStatusOutputSchema, ValidatorContributionModel, ValidatorStatusModel
from services.contributeService import fetch_validator_status_by_contribution
from services.languageTranslationService import get_agents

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

        response_obj = ValidatorContributionModel(
            agent_id=agent_id,
            name=name,
            branch=branch,
            validators=validators
        )

        response_dict = response_obj.dict()
        flat_payload = []

        flat_payload.append({"name": response_dict.get("name")})

        print("flat_payload",flat_payload)

         # Fields to translate
        translating_fields = ["name", "validator_name", "validator_status"]

        # Call translation
        translated = await get_agents(
            flat_payload,
            kwargs.get("lang", "en-English"),
            translating_fields
        )
        print("translated",translated)

        idx = 0

        # Update name
        response_dict["name"] = translated[idx].get("name", response_dict["name"])
        idx += 1

        # Update validators
        for v in response_dict.get("validators", []):
            v["validator_name"] = translated[idx].get("validator_name", v["validator_name"])
            v["validator_status"] = translated[idx].get("validator_status", v["validator_status"])
            idx += 1
        
        print("response_dict",response_dict)

        return FetchValidatorStatusOutputSchema(
            status_code=200,
            status_message="Success",
            data=response_dict
        )
        # return FetchValidatorStatusOutputSchema(
        #     status_code=200,
        #     status_message="Success",
        #     data=ValidatorContributionModel(
        #         agent_id=agent_id,
        #         name=name,
        #         branch=branch,
        #         validators=validators
        #     )
        # )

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