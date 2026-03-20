from graphene import ObjectType,Int,String,Boolean,List,Union,Field

class SessionIdDetails(ObjectType):
    session_id = String()
    is_new = Boolean()

class MessageObject(ObjectType):
    message = String()

class CheckSessionIdDataUnion(Union):
    class Meta:
        types = (SessionIdDetails, MessageObject)

class CheckSessionIdOutputSchema(ObjectType):
    status_code = Int()
    status_message = String()
    data = Field(CheckSessionIdDataUnion)
