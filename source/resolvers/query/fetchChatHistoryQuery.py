import json
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchChatHistorySchema import ChatHistoryOutputSchema, ChatHistoryModel,ConversationMessage

async def fetch_chat_history(root,info,session_id):
    try:
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))
        query = """
            SELECT
                session_id,
                user_name,
                asset_id,
                conversation,
                updated_at
            FROM neump.chat_history
            WHERE session_id = $1
        """
        async with db_pool.acquire() as connection:
            record = await connection.fetchrow(query,session_id)
            conversation = record["conversation"]
            if conversation is None:
                conversation = []
            elif isinstance(conversation, str):
                conversation = json.loads(conversation)

            conversation_messages = [
                ConversationMessage(
                    role=msg.get("role"),
                    content=msg.get("content")
                )
                for msg in conversation
            ]

            chat_history_data = [ChatHistoryModel(
                session_id=record["session_id"],
                user_name=record["user_name"],
                asset_id=record["asset_id"],
                conversation=conversation_messages,
                updated_at=record["updated_at"]
            )]

        return ChatHistoryOutputSchema(
            status_code=200,
            status_message="Success",
            data=chat_history_data
        )
    except Exception as e:
        print(f"ERROR while Fetching Chat History: {str(e)}")
        return ChatHistoryOutputSchema(
            status_code=500,
            status_message="Failed",
            data=[]
        )
    

'''query fetchChatHistory {
    fetchChatHistory(sessionId: "session_id") {
        statusCode
        statusMessage
        data {
            sessionId
            userName
            assetId
            conversation
            updatedAt
        }
    }
}'''
