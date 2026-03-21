from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchChatHistorySchema import ChatHistoryOutputSchema, ChatHistoryModel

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
            records = await connection.fetch(query)
            fetch_chat_history = [ChatHistoryModel(
                session_id=r["session_id"],
                user_name=r["user_name"],
                asset_id=r["asset_id"],
                conversation=r["conversation"],
                updated_at=r["updated_at"]
            )
            for r in records
        ]
        return ChatHistoryOutputSchema(
            status_code=200,
            status_message="Success",
            data=fetch_chat_history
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