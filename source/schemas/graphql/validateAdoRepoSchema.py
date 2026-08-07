from graphene import ObjectType, String, Int, List, Field, JSONString


class AdoValidationStep(ObjectType):
	step = String()          # "create_repository" | "push_code" | "delete_repository"
	tool_name = String()
	status = String()        # "success" | "failed" | "skipped"
	message = String()
	data = JSONString()


class ValidateAdoRepoOutputSchema(ObjectType):
	status = String()                 # overall "success" | "failed"
	status_code = Int()               # 200 | 500
	repository_url = String()         # computed ADO Git URL
	overall_status = String()
	steps = List(AdoValidationStep)
