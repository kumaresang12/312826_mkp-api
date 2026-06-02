from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchValidatorStatusSchema import (
    FetchValidatorStatusOutputSchema,
    ValidatorContributionModel,
    ValidatorStatusModel
)
from services.contributeService import fetch_validator_status_by_contribution
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR
from services.languageTranslationService import get_agents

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

        data_dict = {
            "agent_id": rows[0]["agent_id"],
            "name": rows[0]["name"],
            "branch": rows[0]["branch"],
            "validators": []
        }

        for row in rows:
            if row["validation_id"] is not None:
                data_dict["validators"].append({
                    "validation_id": row["validation_id"],
                    "validator_id": row["validator_id"],
                    "validator_name": row["validator_name"],
                    "validator_status": row["validator_status"],
                    "updated_at": row["updated_at"]
                })

        lang = kwargs.get("lang", "en-English")

        top_payload = [{"name": data_dict["name"]}]

        translated_top = await get_agents(
            top_payload,
            lang,
            ["name"]
        )

        if translated_top:
            data_dict["name"] = translated_top[0].get("name", data_dict["name"])

        validator_payload = [
            {"validator_name": v.get("validator_name")}
            for v in data_dict.get("validators", [])
        ]

        if validator_payload:
            translated_validators = await get_agents(
                validator_payload,
                lang,
                ["validator_name"]
            )

            for i, t in enumerate(translated_validators):
                data_dict["validators"][i]["validator_name"] = t.get(
                    "validator_name",
                    data_dict["validators"][i]["validator_name"]
                )

        validators = [
            ValidatorStatusModel(
                validation_id=v["validation_id"],
                validator_id=v["validator_id"],
                validator_name=v["validator_name"],
                validator_status=v["validator_status"],
                updated_at=v["updated_at"]
            )
            for v in data_dict.get("validators", [])
        ]

        return FetchValidatorStatusOutputSchema(
            status_code=200,
            status_message="Success",
            data=ValidatorContributionModel(
                agent_id=data_dict["agent_id"],
                name=data_dict["name"],
                branch=data_dict["branch"],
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