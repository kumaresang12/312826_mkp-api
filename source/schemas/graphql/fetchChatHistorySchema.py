import graphene

class ConversationMessage(graphene.ObjectType):
    role = graphene.String()
    content = graphene.String()

class ChatHistoryModel(graphene.ObjectType):
    session_id = graphene.UUID()
    user_name = graphene.String()
    asset_id = graphene.String()
    conversation = graphene.List(ConversationMessage)
    updated_at = graphene.DateTime()
    next_prompt = graphene.List(graphene.String)

class ChatHistoryOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.List(ChatHistoryModel)
