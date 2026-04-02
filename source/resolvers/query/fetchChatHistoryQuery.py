from datetime import datetime
import json
from langchain_openai import AzureChatOpenAI
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchChatHistorySchema import ChatHistoryOutputSchema, ChatHistoryModel,ConversationMessage
from resolvers.query.invokeAgentRuntime import fetch_chat_history as fetch_chat_history_helper
from resolvers.query.invokeAgentRuntime import generate_next_prompt
from services.languageTranslationService import get_agents

async def fetch_chat_history(root,info,session_id,asset_id,username,lang):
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
            agent_details = await connection.fetchrow(
                        """
                        SELECT name, capabilities, description
                        FROM neump.agent
                        WHERE asset_id = $1
                        """,
                        asset_id
                    )
            if not agent_details:
                raise Exception(f"No agent details found for asset_id: {asset_id}")
            print("agent table details : ",agent_details)

            agent_name = agent_details["name"]  # default response if name is not present
            agent_type = agent_details["capabilities"]
            description = agent_details["description"] 
            if record is None:                                
                intro_response, suggested_questions = await initial_chat_history(agent_name,agent_type,description)  # create initial chat history record
                # intro_response = initial_chat.get("intro_message","Hey I am your assistant, how can I help you?")
                # suggested_questions = initial_chat.get("suggested_questions", [])
                print(intro_response)
                print(suggested_questions)
                
                update_initial_chat_data_response = await update_initial_chat_history(session_id,username,asset_id,intro_response)  # update chat history with intro message
                # language translation changes
                print("update_initial_chat_data_response : ",update_initial_chat_data_response)
                translating_fields = ["content"]
                print('lang : ',lang)
                translated_data = await get_agents(update_initial_chat_data_response, lang, translating_fields)
                print("after update_initial_chat_data_response translate : ",translated_data)
                translating_data = [
                    {"suggested_questions" : suggested_questions}
                ]
                translating_fields = ["suggested_questions"]
                translated_suggested_questions = await get_agents(translating_data, lang, translating_fields)
                suggested_questions = translated_suggested_questions[0]["suggested_questions"]
                print("after suggested_questions translate : ",suggested_questions)
                
                conversation_messages = [
                    ConversationMessage(
                        role=msg.get("role"),
                        content=msg.get("content")
                    )
                    for msg in translated_data
                ]
                updated_at = datetime.now()  # get the current timestamp for updated_at field
                return ChatHistoryOutputSchema(
                    status_code=200,
                    status_message="Success",
                    data= [ChatHistoryModel(
                        session_id=session_id,
                        user_name=username,
                        asset_id=asset_id,
                        conversation=conversation_messages,
                        updated_at=updated_at,
                        next_prompt=suggested_questions
                    )]

                )
            conversation = record["conversation"]
            if conversation is None:
                conversation = []
            elif isinstance(conversation, str):
                conversation = json.loads(conversation)
            
            # language translation changes
            print("conversation : ",conversation)
            translating_fields = ["content"]
            print('lang : ',lang)
            translated_data = await get_agents(conversation, lang, translating_fields)
            print("after conversation translate : ",translated_data)

            conversation_messages = [
                ConversationMessage(
                    role=msg.get("role"),
                    content=msg.get("content")
                )
                for msg in conversation
            ]
            chat_history = await fetch_chat_history_helper(session_id)
            generate_next_prompt_response = await generate_next_prompt(chat_history[-10:], {"agent_name":agent_name , "agent_type": agent_type, "description": description}, turn_count=len(chat_history))
            print(f"Next prompt generation response: {generate_next_prompt_response}")

            translating_data = [
                {"suggested_questions" : generate_next_prompt_response}
            ]
            translating_fields = ["suggested_questions"]
            translated_suggested_questions = await get_agents(translating_data, lang, translating_fields)
            generate_next_prompt_response = translated_suggested_questions[0]["suggested_questions"]
            print("after suggested_questions translate : ",generate_next_prompt_response)

            chat_history_data = [ChatHistoryModel(
                session_id=record["session_id"],
                user_name=record["user_name"],
                asset_id=record["asset_id"],
                conversation=conversation_messages,
                updated_at=record["updated_at"],
                next_prompt=generate_next_prompt_response  # using agent_type as next_prompt for demonstration, can be enhanced to fetch specific next prompts based on conversation context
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
    

async def initial_chat_history(agent_name,agent_type,description):
    try:
        print("inside initial chat history function")
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))
        # ensure to fetch the llm config details from DB
        async with db_pool.acquire() as conn:
            llm_config = await conn.fetchrow(
                """
                SELECT model,endpoint,token
                FROM neump.llm_config
                WHERE provider = 'Azure OpenAI'
                """
            )
        if not llm_config:
            raise Exception("Azure OpenAI configuration not found in the database.")
        

        endpoint = llm_config.get("endpoint")
        api_key = llm_config.get("token")
        deployment_name = llm_config.get("model")  # model deployment
        api_version = "2024-02-15-preview"

        if not endpoint or not api_key or not deployment_name:
            raise Exception("Missing Azure OpenAI credentials")
        
        llm = AzureChatOpenAI(
            azure_endpoint=endpoint,
            api_key=api_key,
            azure_deployment=deployment_name,
            api_version=api_version,
            temperature=0,
            max_retries=2,
        )

        print("Initialized AzureChatOpenAI:", llm)


        # Build prompt with agent context
        # agent_name = agent_details.get("agent_name", "AI Assistant")
        # agent_type = agent_details.get("agent_type", "general assistant")
        # description = agent_details.get("description", "No description available.")

        prompt = f"""
            You are {agent_name}, a {agent_type}.

            Your task is to generate:
            1. A friendly and informative introduction message (5–6 lines) explaining:
            - Who you are
            - What you do
            - Your key capabilities (based on description)
            - Keep it conversational and engaging (like a smart assistant)

            2. Then generate 3–4 short natural follow-up user questions.

            Agent Details:
            {description}

            Rules:
            - Introduction should be engaging and human-like
            - Mention capabilities naturally (not as a list)
            - Keep total intro within 5–6 lines
            - Questions should be short and relevant
            - No explanations
            - you can use emojis to make the intro more friendly and engaging
            - suggested questions should be in natural language, as if a user is asking them after reading the intro it should not be any random questions it should be relevant to the intro message

            Output format (STRICT JSON):
            {{
            "intro_message": "string",
            "suggested_questions": ["Question 1", "Question 2", "Question 3"]
            }}

            Example tone:
            👋 Welcome! I'm the Outage Detection & Response Agent. I monitor systems in real-time and help detect issues early.
            I analyze multiple data sources to identify anomalies and ensure smooth operations.
            Would you like me to check something for you?
            Suggested questions:
            - Can you give me a system status update?
            - What anomalies have you detected recently?
            - How can you help me with performance monitoring?
        """
        print("prompt details : ", prompt)

        #Azure OpenAI API call
        messages = [
            (
                "system",
                "You are a helpful assistant that generates follow-up questions based on the agent's response and context.",
            ),
            ("human", prompt),
        ]
        result = llm.invoke(messages)
        print("Raw AI response:", result)
        
        #Extract response
        content = result.content
        print("AI response content:", content)

        #Try parsing JSON list
        response = json.loads(content)
        print("Parsed response:", response)
        print(type(content))
        print(type(response))
        
        return response.get("intro_message"), response.get("suggested_questions")  # max 4 prompts

    except Exception as e:
        print(f"Error generating next prompts: {str(e)}")

        # fallback prompts
        return "Hi, I'm your assistant. How can I help you?",[]


async def update_initial_chat_history(runtime_session_id,username,asset_id,agent_response):
    # This function can be used to update the chat history for a given session ID
    #check session id present in chat history or not 
    #update the {"role": "user", "content": user_prompt} and {"role": "assistant", "content": agent_response} together
    try:
        print("inside update chat history function")
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))
        # ensure AI response is also stored in chat history
        async with db_pool.acquire() as conn:
            chat_history = await conn.fetchrow(
                """
                SELECT conversation
                FROM neump.chat_history
                WHERE session_id = $1
                """,
                runtime_session_id
            )
            print(chat_history)
            print(type(chat_history))

            if chat_history:
                conversation = chat_history['conversation']
                print(type(chat_history))
                if isinstance(conversation, str):
                    conversation = json.loads(conversation)
                print(type(chat_history))
                # conversation.append({"role": "user", "content": user_prompt})
                conversation.append({"role": "assistant", "content": agent_response})
                await conn.execute(
                    """
                    UPDATE neump.chat_history
                    SET conversation = $1, updated_at = CURRENT_TIMESTAMP
                    WHERE session_id = $2
                    """,
                    json.dumps(conversation),
                    runtime_session_id
                )
            else:
                conversation = [
                            {"role": "assistant", "content": agent_response}
                            ]
                await conn.execute(
                    """
                    INSERT INTO neump.chat_history (session_id, user_name, asset_id, conversation)
                    VALUES ($1, $2, $3, $4)
                    """,
                    runtime_session_id,
                    username,
                    asset_id,
                    json.dumps(conversation)
                )

            
        return conversation
    except Exception as e:
        print(f"ERROR while updating chat history: {str(e)}")
        raise Exception("Failed to update chat history.")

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
