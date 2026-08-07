from graphene import ObjectType, String, Int, Field, JSONString


class CreateRepositoryDetails(ObjectType):
	tool_name = String()
	status = String()
	message = String()
	data = JSONString()


class CreateRepositoryOutputSchema(ObjectType):
	status = String()
	status_code = Int()
	details = Field(CreateRepositoryDetails)
