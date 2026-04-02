from graphene import ObjectType,Int,String,Boolean,List,Union,Field

class AgentRuntimeOutputDetails(ObjectType):
   agent_response = String()
   next_prompt = List(String)
   expected_format = String()

#class MessageObject(ObjectType):
#    message = String()

#class InvokeAgentRuntimeDataUnion(Union):
#    class Meta:
#        types = (AgentRuntimeOutputDetails, MessageObject)  
    
class InvokeAgentRuntimeOutputSchema(ObjectType):
    status_code = Int()
    status_message = String()
    data = Field(AgentRuntimeOutputDetails)
    # data = String()




