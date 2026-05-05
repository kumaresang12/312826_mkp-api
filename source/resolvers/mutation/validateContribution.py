import asyncio
from graphene import Mutation, UUID, String, List, Int, NonNull
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.validateContributionSchema import ValidateContributionResponseSchema, ValidateContributionAgentResult
from services.contributeService import get_validations_by_names, insert_contribution_validations, update_agent_status
from services.triggerValidatorAgentsService import run_validation_checks
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR

class ValidateContributionMutation(Mutation):
    class Arguments:
        repo_url = String(required=True)
        branch = String(required=True)
        domains = List(NonNull(String), required=True)
        contribution_id = UUID(required=True)
        contribution_asset = String(required=True)
        created_by = String(required=True)
        validators = List(NonNull(String), required=True)
        department_id = NonNull(Int)
        agent_id = NonNull(Int)

    Output = ValidateContributionResponseSchema

    @require_roles_with_response(ValidateContributionResponseSchema, ADMIN, CONTRIBUTOR)
    async def mutate(self, info, **kwargs):
        try:
            repo_url = kwargs["repo_url"]
            branch = kwargs["branch"]
            domains = kwargs["domains"]
            contribution_id = kwargs["contribution_id"]
            contribution_asset = kwargs["contribution_asset"]
            created_by = kwargs["created_by"]
            validators = kwargs["validators"]
            department_id = kwargs["department_id"]

            # Get access token from cookies (if required)
            auth_header = info.context.get("request").headers.get("authorization")
            if not auth_header or not auth_header.startswith("Bearer "):
                return ValidateContributionResponseSchema(
                    status_code=401,
                    status_message="Authorization Bearer token required",
                    contribution_id=contribution_id,
                    compliance_checks=[]
                )
            access_token = auth_header.split(" ", 1)[1]

            # Get DB pool
            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            # Fetch compliance checks
            compliance_checks = await get_validations_by_names(db_pool, validators, department_id)
            if not compliance_checks:
                agent_update_status = await update_agent_status(
                    db_pool=db_pool,
                    agent_id=kwargs["agent_id"],
                    status="validated"
                )
                if not agent_update_status:
                    return ValidateContributionResponseSchema(
                        status_code=500,
                        status_message="Failed to update validation status",
                        contribution_id=contribution_id,
                        compliance_checks=[]
                    )

                return ValidateContributionResponseSchema(
                    status_code=404,
                    status_message="No compliance checks configured",
                    contribution_id=contribution_id,
                    compliance_checks=[]
                )

            # Insert validation tasks
            validation_ids = await insert_contribution_validations(
                db_pool=db_pool,
                contribution_id=contribution_id,
                asset_type_id=1,
                compliance_checks=compliance_checks,
                created_by=created_by
            )

            if not validation_ids:
                return ValidateContributionResponseSchema(
                    status_code=500,
                    status_message="Failed to create validation tasks",
                    contribution_id=contribution_id,
                    compliance_checks=[]
                )

            agent_status = await update_agent_status(
                db_pool=db_pool,
                agent_id=kwargs["agent_id"],
                status="validating"
            )

            if not agent_status:
                return ValidateContributionResponseSchema(
                    status_code=500,
                    status_message="Failed to update validation status",
                    contribution_id=contribution_id,
                    compliance_checks=[]
                )

            # Run compliance checks asynchronously (non-blocking)
            asyncio.create_task(
                run_validation_checks(
                    compliance_checks=compliance_checks,
                    validation_ids=validation_ids,
                    payload={
                        "repo_url": repo_url,
                        "branch": branch,
                        "domains": domains,
                        "contribution_id": contribution_id,
                        "contribution_asset": contribution_asset,
                        "created_by": created_by
                    },
                    access_token=access_token
                )
            )

            compliance_checks = [
                ValidateContributionAgentResult(
                    validation_id=v,
                    validator_name=a["validation_name"]
                )
                for a, v in zip(compliance_checks, validation_ids)
            ]

            return ValidateContributionResponseSchema(
                status_code=200,
                status_message="Validation started",
                contribution_id=contribution_id,
                compliance_checks=compliance_checks
            )

        except Exception as e:
            print(str(e))
            return ValidateContributionResponseSchema(
                status_code=500,
                status_message="Failed to validate",
                contribution_id=kwargs.get("contribution_id"),
                compliance_checks=[]
            )


'''
mutation validateContribution {
    validateContribution(
        branch: "<branch>"
        contributionId: "<contribution_id>"
        contributionAsset: "<contribution_asset_name>"
        domains: "<domains>"
        repoUrl: "<repo_url>"
        createdBy: "<user>"
        validators: "[<validator_names_list>]"
        departmentId: <department_id>
        agentId: <agent_id>
    ) {
        statusCode
        statusMessage
        contributionId
        complianceChecks {
            validationId
            validatorName
        }
    }
}
'''