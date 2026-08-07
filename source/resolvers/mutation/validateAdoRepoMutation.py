from graphene import Mutation, String, List
from graphene.types.generic import GenericScalar

from schemas.graphql.validateAdoRepoSchema import (
	ValidateAdoRepoOutputSchema,
	AdoValidationStep,
)
from services.validateAdoRepoService import (
	validate_ado_repository_access,
	DEFAULT_VALIDATION_BRANCH,
	DEFAULT_COMMIT_MESSAGE,
)
from services.scmMcpCommon import DEFAULT_ADO_BASE_URL, DEFAULT_SCM_TYPE


class ValidateAdoRepoMutation(Mutation):
	"""
	Master orchestration mutation for ADO repository accessibility validation.

	Sequence:
		1. createRepository        (provision_repo_with_collaborator)
		2. pushCode                (commit_code)  -> uses URL built from
													base_url + namespace +
													workspace + repo_name
		3. deleteRepository        (deprovision_repo_and_revoke_access)

	Delete is executed as a best-effort cleanup so the ADO project is left
	clean regardless of intermediate failures.
	"""

	class Arguments:
		repo_name = String(required=True)
		admin_token = String(required=True)
		collaborator_username = String(required=True)
		namespace = String(required=True)   # ADO organization
		workspace = String(required=True)   # ADO project
		service_account_username = String()
		visibility = String()
		description = String()
		files = List(GenericScalar)         # optional; a sensible default is used
		branch = String()
		commit_message = String()
		base_url = String()
		scmType = String()

	Output = ValidateAdoRepoOutputSchema

	async def mutate(
		self,
		info,
		repo_name,
		admin_token,
		collaborator_username,
		namespace,
		workspace,
		service_account_username=None,
		visibility="private",
		description="Created for ADO accessibility validation",
		files=None,
		branch=DEFAULT_VALIDATION_BRANCH,
		commit_message=DEFAULT_COMMIT_MESSAGE,
		base_url=DEFAULT_ADO_BASE_URL,
		scmType=DEFAULT_SCM_TYPE,
	):
		try:
			result = await validate_ado_repository_access(
				admin_token=admin_token,
				namespace=namespace,
				workspace=workspace,
				repo_name=repo_name,
				collaborator_username=collaborator_username,
				service_account_username=service_account_username,
				files=files,
				branch=branch,
				commit_message=commit_message,
				visibility=visibility,
				description=description,
				base_url=base_url,
				scm_type=scmType,
			)

			overall_status = result.get("overall_status")
			is_ok = overall_status in ("success", "warning")
			return ValidateAdoRepoOutputSchema(
				status=overall_status if overall_status else "failed",
				status_code=200 if is_ok else 500,
				repository_url=result.get("repository_url"),
				overall_status=overall_status,
				steps=[
					AdoValidationStep(
						step=s.get("step"),
						tool_name=s.get("tool_name"),
						status=s.get("status"),
						message=s.get("message"),
						data=s.get("data") or {},
					)
					for s in result.get("steps", [])
				],
			)

		except Exception as e:
			return ValidateAdoRepoOutputSchema(
				status="failed",
				status_code=500,
				repository_url=None,
				overall_status="failed",
				steps=[
					AdoValidationStep(
						step="internal_error",
						tool_name=None,
						status="failed",
						message=str(e),
						data={},
					)
				],
			)
