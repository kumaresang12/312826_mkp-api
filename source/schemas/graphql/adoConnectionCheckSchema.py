from graphene import ObjectType, String, Int, Field, JSONString


class AdoConnectionCheckDetails(ObjectType):
	tool_name = String()
	status = String()
	message = String()
	data = JSONString()


class AdoConnectionCheckOutputSchema(ObjectType):
	status = String()
	status_code = Int()
	details = Field(AdoConnectionCheckDetails)
