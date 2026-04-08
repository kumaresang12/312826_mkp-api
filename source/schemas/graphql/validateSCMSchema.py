from graphene import ObjectType,Int,String,Boolean,List,Union,Field, JSONString

class ToolValidationStatusSchema(ObjectType):
    tool_name = String()
    status = String()   
    message = String()  


class ValidationDetailsSchema(ObjectType):
    overall_status = String()  
    validations = List(ToolValidationStatusSchema)


class FetchToolsOutputSchema(ObjectType):
    status = String()       
    status_code = Int()
    details = Field(ValidationDetailsSchema)