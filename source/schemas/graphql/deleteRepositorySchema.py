from graphene import ObjectType, String, Int, Field, JSONString


class DeleteRepositoryDetails(ObjectType):
	tool_name = String()
	status = String()
	message = String()
	data = JSONString()


class DeleteRepositoryOutputSchema(ObjectType):
	status = String()
	status_code = Int()
	details = Field(DeleteRepositoryDetails)
