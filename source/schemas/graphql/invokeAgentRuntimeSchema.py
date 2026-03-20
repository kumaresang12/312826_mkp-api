import graphene

class AgentRuntimeOutputDetails(graphene.ObjectType):
    output = graphene.String()

class MessageObject(graphene.ObjectType):
    message = graphene.String()

class InvokeAgentRuntimeDataUnion(graphene.Union):
    class Meta:
        types = (AgentRuntimeOutputDetails, MessageObject)  
    
class InvokeAgentRuntimeOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.Field(InvokeAgentRuntimeDataUnion)


