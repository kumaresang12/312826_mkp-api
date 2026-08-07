"""
Orchestrator service that runs a full end-to-end ADO repository
accessibility validation using the existing per-tool services:

	1. create_ado_repository        (SCM MCP tool: provision_repo_with_collaborator)
	2. push_code_to_ado_repository  (SCM MCP tool: commit_code)
	3. delete_ado_repository        (SCM MCP tool: deprovision_repo_and_revoke_access)

Delete always runs (best-effort cleanup) even if the push step fails, so
the environment is left clean.
"""
from typing import Any, Dict, List, Optional

from services.scmMcpCommon import DEFAULT_ADO_BASE_URL, DEFAULT_SCM_TYPE
from services.createRepositoryService import create_ado_repository
from services.pushCodeService import push_code_to_ado_repository
from services.deleteRepositoryService import delete_ado_repository


DEFAULT_VALIDATION_BRANCH = "main"
DEFAULT_COMMIT_MESSAGE = "ADO accessibility validation commit"
DEFAULT_FILES: List[Dict[str, Any]] = [
	{
		"path": "ado-validation.txt",
		"content": "ADO repository accessibility validation - safe to delete.\n",
		"action": "create",
	}
]


def build_repository_url(base_url: str, namespace: str, workspace: str, repo_name: str) -> str:
	base = (base_url or DEFAULT_ADO_BASE_URL).rstrip("/")
	return f"{base}/{namespace}/{workspace}/_git/{repo_name}"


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


async def validate_ado_repository_access(
	admin_token: str,
	namespace: str,
	workspace: str,
	repo_name: str,
	collaborator_username: str,
	service_account_username: Optional[str] = None,
	files: Optional[List[Dict[str, Any]]] = None,
	branch: str = DEFAULT_VALIDATION_BRANCH,
	commit_message: str = DEFAULT_COMMIT_MESSAGE,
	visibility: str = "private",
	description: str = "Created for ADO accessibility validation",
	base_url: str = DEFAULT_ADO_BASE_URL,
	scm_type: str = DEFAULT_SCM_TYPE,
) -> Dict[str, Any]:
	"""
	Runs the three-step lifecycle test and returns a per-step summary.
	"""
	steps: List[Dict[str, Any]] = []
	repository_url = build_repository_url(base_url, namespace, workspace, repo_name)
	files_to_push = files if files else DEFAULT_FILES

	# ---------------- Step 1: create ----------------
	create_result = await create_ado_repository(
		admin_token=admin_token,
		namespace=namespace,
		workspace=workspace,
		repo_name=repo_name,
		collaborator_username=collaborator_username,
		service_account_username=service_account_username,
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
			repository=repository_url,
			branch=branch,
			commit_message=commit_message,
			files=files_to_push,
			base_url=base_url,
			scm_type=scm_type,
		)

		# ADO branch policy blocking direct push is NOT a real failure -
		# it proves the client + MCP + ADO chain is working AND that the
		# target branch is properly protected. Reclassify as a warning.
		push_message = push_result.get("message") or ""
		if push_result.get("status") != "success" and "TF402455" in push_message:
			push_result = {
				**push_result,
				"status": "warning",
				"message": (
					f"{push_message} "
					"(Treated as warning: branch is policy-protected; "
					"API path is functional and repository is accessible.)"
				),
			}

		steps.append(_step("push_code", push_result))
		# Treat both "success" and "warning" as acceptable for overall status.
		push_ok = push_result.get("status") in ("success", "warning")
	else:
		steps.append(_skipped("push_code", "commit_code",
							  "Skipped because create_repository failed"))
		push_ok = False

	# ---------------- Step 3: delete (always attempted if create succeeded) ----------------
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
