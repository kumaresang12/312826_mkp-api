from graphene import Mutation, String, List
from graphene.types.generic import GenericScalar

from schemas.graphql.validateGitlabRepoSchema import (
	ValidateGitlabRepoOutputSchema,
	GitlabValidationStep,
)
from services.validateGitlabRepoService import (
	validate_gitlab_repository_access,
	DEFAULT_VALIDATION_BRANCH,
	DEFAULT_COMMIT_MESSAGE,
	DEFAULT_GITLAB_BASE_URL,
	DEFAULT_GITLAB_SCM_TYPE,
)


class ValidateGitlabRepoMutation(Mutation):
	"""
	Master orchestration mutation for GitLab project (repository)
	accessibility validation.

	Sequence:
		1. createRepository        (provision_repo_with_collaborator, scm_type=gitlab)
		2. pushCode                (commit_code, scm_type=gitlab)
		3. deleteRepository        (deprovision_repo_and_revoke_access, scm_type=gitlab)

	Delete is executed as a best-effort cleanup so the GitLab group is
	left clean regardless of intermediate failures.

	Does not disturb the existing ADO flow (`validateAdoRepo`); it reuses
	the same underlying per-tool services with scm_type="gitlab".
	"""

	class Arguments:
		repo_name = String(required=True)
		admin_token = String(required=True)
		collaborator_username = String(required=True)
		namespace = String(required=True)   # GitLab group path (e.g. "contribution")
		workspace = String()                 # optional / unused for GitLab connectivity
		visibility = String()
		description = String()
		files = List(GenericScalar)          # optional; a sensible default is used
		branch = String()
		commit_message = String()
		base_url = String()
		scmType = String()

	Output = ValidateGitlabRepoOutputSchema

	async def mutate(
		self,
		info,
		repo_name,
		admin_token,
		collaborator_username,
		namespace,
		workspace="",
		visibility="private",
		description="Created for GitLab accessibility validation",
		files=None,
		branch=DEFAULT_VALIDATION_BRANCH,
		commit_message=DEFAULT_COMMIT_MESSAGE,
		base_url=DEFAULT_GITLAB_BASE_URL,
		scmType=DEFAULT_GITLAB_SCM_TYPE,
	):
		try:
			result = await validate_gitlab_repository_access(
				admin_token=admin_token,
				namespace=namespace,
				workspace=workspace or "",
				repo_name=repo_name,
				collaborator_username=collaborator_username,
				files=files,
				branch=branch,
				commit_message=commit_message,
				visibility=visibility,
				description=description,
				base_url=base_url or DEFAULT_GITLAB_BASE_URL,
				scm_type=scmType or DEFAULT_GITLAB_SCM_TYPE,
			)

			overall_status = result.get("overall_status")
			is_ok = overall_status in ("success", "warning")
			return ValidateGitlabRepoOutputSchema(
				status=overall_status if overall_status else "failed",
				status_code=200 if is_ok else 500,
				repository_url=result.get("repository_url"),
				overall_status=overall_status,
				steps=[
					GitlabValidationStep(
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
			return ValidateGitlabRepoOutputSchema(
				status="failed",
				status_code=500,
				repository_url=None,
				overall_status="failed",
				steps=[
					GitlabValidationStep(
						step="internal_error",
						tool_name=None,
						status="failed",
						message=str(e),
						data={},
					)
				],
			)
