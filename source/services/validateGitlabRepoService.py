"""
Orchestrator service that runs an end-to-end GitLab project (repository)
accessibility validation using the SAME existing per-tool services used
by the ADO flow. Only difference is `scm_type="gitlab"` and the URL shape.

	1. create_ado_repository        (SCM MCP tool: provision_repo_with_collaborator)
	2. push_code_to_ado_repository  (SCM MCP tool: commit_code)
	3. delete_ado_repository        (SCM MCP tool: deprovision_repo_and_revoke_access)

The underlying MCP tools are provider-agnostic and dispatch to the
GitLab adapter when scm_type="gitlab", so no service duplication is
needed. This module ONLY handles GitLab-specific defaults and URL
formatting; the ADO chain (validateAdoRepoService) is untouched.

Delete always runs as best-effort cleanup so the GitLab group is left
clean regardless of intermediate failures.
"""
from typing import Any, Dict, List, Optional

from services.scmMcpCommon import DEFAULT_ADO_BASE_URL
from services.createRepositoryService import create_ado_repository
from services.pushCodeService import push_code_to_ado_repository
from services.deleteRepositoryService import delete_ado_repository


DEFAULT_GITLAB_BASE_URL = "https://gitlab.com"
DEFAULT_GITLAB_SCM_TYPE = "gitlab"
DEFAULT_VALIDATION_BRANCH = "main"
DEFAULT_COMMIT_MESSAGE = "GitLab accessibility validation commit"
DEFAULT_FILES: List[Dict[str, Any]] = [
	{
		"path": "gitlab-validation.txt",
		"content": "GitLab repository accessibility validation - safe to delete.\n",
		"action": "create",
	}
]


def build_repository_url(base_url: str, namespace: str, repo_name: str) -> str:
	"""GitLab repo URL: {base_url}/{namespace}/{repo_name}.git"""
	base = (base_url or DEFAULT_GITLAB_BASE_URL).rstrip("/")
	return f"{base}/{namespace}/{repo_name}.git"


def _step(name: str, result: Dict[str, Any]) -> Dict[str, Any]:
	return {
		"step": name,
		"tool_name": result.get("tool_name"),
		"status": result.get("status"),
		"message": result.get("message"),
		"data": result.get("data") or {},
	}


def _skipped(name: str, tool_name: str, reason: str) -> Dict[str, Any]:
	return {
		"step": name,
		"tool_name": tool_name,
		"status": "skipped",
		"message": reason,
		"data": {},
	}


async def validate_gitlab_repository_access(
	admin_token: str,
	namespace: str,
	repo_name: str,
	collaborator_username: str,
	workspace: str = "",
	files: Optional[List[Dict[str, Any]]] = None,
	branch: str = DEFAULT_VALIDATION_BRANCH,
	commit_message: str = DEFAULT_COMMIT_MESSAGE,
	visibility: str = "private",
	description: str = "Created for GitLab accessibility validation",
	base_url: str = DEFAULT_GITLAB_BASE_URL,
	scm_type: str = DEFAULT_GITLAB_SCM_TYPE,
) -> Dict[str, Any]:
	"""
	Runs the three-step GitLab project lifecycle test and returns
	a per-step summary.

	Args:
		namespace: GitLab group path (e.g. "contribution" or "contribution/subgroup")
		workspace: unused for GitLab connectivity but forwarded for MCP contract
					compatibility; defaults to "".
		repo_name: GitLab project name to create/push/delete.
	"""
	steps: List[Dict[str, Any]] = []
	repository_url = build_repository_url(base_url, namespace, repo_name)
	# GitLab python-gitlab client expects `projects.get("<namespace>/<repo>")`
	# (path with namespace) or a numeric project id - NOT a full clone URL.
	# We keep `repository_url` for the response payload, but pass the
	# path form to the commit_code MCP tool so GitLabAdapter.__init__ can
	# resolve `self.project` correctly.
	repository_for_push = f"{namespace}/{repo_name}"
	files_to_push = files if files else DEFAULT_FILES

	# ---------------- Step 1: create ----------------
	create_result = await create_ado_repository(
		admin_token=admin_token,
		namespace=namespace,
		workspace=workspace,
		repo_name=repo_name,
		collaborator_username=collaborator_username,
		service_account_username=None,   # GitLab does not use ADO service account
		visibility=visibility,
		description=description,
		base_url=base_url,
		scm_type=scm_type,
	)
	steps.append(_step("create_repository", create_result))
	create_ok = create_result.get("status") == "success"

	# ---------------- Step 2: push ----------------
	if create_ok:
		push_result = await push_code_to_ado_repository(
			token=admin_token,
			repository=repository_for_push,
			branch=branch,
			commit_message=commit_message,
			files=files_to_push,
			base_url=base_url,
			scm_type=scm_type,
		)

		# GitLab protected-branch push rejections should not fail the
		# whole validation - the API path is proven working. Treat as
		# warning, similar to how ADO's TF402455 is handled.
		push_message = (push_result.get("message") or "").lower()
		is_protected_branch_reject = push_result.get("status") != "success" and (
			"protected branch" in push_message
			or "you are not allowed to push" in push_message
		)
		if is_protected_branch_reject:
			push_result = {
				**push_result,
				"status": "warning",
				"message": (
					f"{push_result.get('message')} "
					"(Treated as warning: branch is protected; "
					"API path is functional and project is accessible.)"
				),
			}

		steps.append(_step("push_code", push_result))
		push_ok = push_result.get("status") in ("success", "warning")
	else:
		steps.append(_skipped("push_code", "commit_code",
							  "Skipped because create_repository failed"))
		push_ok = False

	# ---------------- Step 3: delete (best-effort cleanup) ----------------
	if create_ok:
		delete_result = await delete_ado_repository(
			admin_token=admin_token,
			namespace=namespace,
			workspace=workspace,
			repo_name=repo_name,
			collaborator_username=collaborator_username,
			base_url=base_url,
			scm_type=scm_type,
		)
		steps.append(_step("delete_repository", delete_result))
		delete_ok = delete_result.get("status") == "success"
	else:
		steps.append(_skipped("delete_repository", "deprovision_repo_and_revoke_access",
							  "Skipped because create_repository failed"))
		delete_ok = False

	overall_ok = create_ok and push_ok and delete_ok
	any_warning = any(s.get("status") == "warning" for s in steps)
	if not overall_ok:
		overall_status = "failed"
	elif any_warning:
		overall_status = "warning"
	else:
		overall_status = "success"

	return {
		"repository_url": repository_url,
		"overall_status": overall_status,
		"steps": steps,
	}
