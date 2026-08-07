from graphene import ObjectType, String, Int, List, Field, JSONString


class GitlabValidationStep(ObjectType):
	step = String()          # "create_repository" | "push_code" | "delete_repository"
	tool_name = String()
	status = String()        # "success" | "failed" | "skipped" | "warning"
	message = String()
	data = JSONString()


class ValidateGitlabRepoOutputSchema(ObjectType):
	status = String()                 # overall "success" | "warning" | "failed"
	status_code = Int()               # 200 | 500
	repository_url = String()         # computed GitLab Git URL
	overall_status = String()
	steps = List(GitlabValidationStep)
