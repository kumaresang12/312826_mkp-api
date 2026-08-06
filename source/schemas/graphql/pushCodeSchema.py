from graphene import ObjectType, String, Int, Field, JSONString


class PushCodeDetails(ObjectType):
	tool_name = String()
	status = String()
	message = String()
	data = JSONString()


class PushCodeOutputSchema(ObjectType):
	status = String()
	status_code = Int()
	details = Field(PushCodeDetails)
