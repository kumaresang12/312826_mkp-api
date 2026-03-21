from graphene import ObjectType,Int,String,Boolean,List,Union,Field

#class AgentRuntimeOutputDetails(ObjectType):
#    output = String()

#class MessageObject(ObjectType):
#    message = String()

#class InvokeAgentRuntimeDataUnion(Union):
#    class Meta:
#        types = (AgentRuntimeOutputDetails, MessageObject)  
    
class InvokeAgentRuntimeOutputSchema(ObjectType):
    status_code = Int()
    status_message = String()
    #data = Field(InvokeAgentRuntimeDataUnion)
    data = String()




