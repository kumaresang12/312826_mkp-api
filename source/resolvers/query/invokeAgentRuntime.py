import json
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from services.AgentCoreService import invoke_agentCore_runtime 
from schemas.graphql.invokeAgentRuntimeSchema import InvokeAgentRuntimeOutputSchema


async def runtime_invocation_handler(root,info,asset_id,agent_runtime_type,username,user_prompt,session_id): 
    try:
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))
        async with db_pool.acquire() as conn:
            result = await conn.fetchrow(
                """
                SELECT aws_bedrock_agentcore, google_vertex_ai, azure_chatgpt, custom_agent_details
                FROM neump.runtime_registry
                WHERE asset_id = $1
                """,
                asset_id
            )

            if not result:
                raise Exception(f"No agent runtime found for asset_id: {asset_id}")
            print("runtime registry agent table details : ",result)

            aws_data = result.get('aws_bedrock_agentcore')
            if isinstance(aws_data, str):
                aws_data = json.loads(aws_data)

            agent_runtime_arn = aws_data.get('arn')
            region = aws_data.get('region')


            #result = json.loads(result['aws_bedrock_agentcore'])
            #agent_runtime_arn = result['arn'] if result else None
            #region = result['region'] if result else None

        print(agent_runtime_arn)
        input_data = json.dumps({"prompt": user_prompt})
        runtime_session_id = session_id  # Use the provided session ID
        if agent_runtime_type == 'AWS_Bedrock_AgentCore':
            print("inside the AWS bed Rock agentcore function")
            response = invoke_agentCore_runtime(
                agent_runtime_arn=agent_runtime_arn,
                input_data=input_data,
                region=region,
                runtime_session_id=runtime_session_id,
                qualifier="DEFAULT"
            )
            
            print("AgentCore response : ",response)
            #agentCore_response = response["response"].read().decode("utf-8")
            agentCore_response = response["response"]
            print(agentCore_response)

        update_chat_history_response = await update_chat_history(runtime_session_id,username,asset_id,user_prompt,agentCore_response)
        print(f"Chat history after AI response update: {update_chat_history_response}")
        if agent_runtime_type == 'Google_Vertex_AI':
            # Call the Google Vertex AI invocation function here
            pass
        
        if agent_runtime_type == 'Azure_ChatGPT':
            # Call the Azure ChatGPT invocation function here
            pass

        if agent_runtime_type == 'Custom':
            # Call the Custom agent invocation function here
            pass

        return InvokeAgentRuntimeOutputSchema(
            status_code=200,
            status_message="Invocation successful",
            data=agentCore_response
        )
    except Exception as e:
        print(f"ERROR while invoking agent runtime: {str(e)}")
        return InvokeAgentRuntimeOutputSchema(
            status_code=500,
            status_message="Invocation failed",
            data="Failed to invoke agent runtime."
        )


async def update_chat_history(runtime_session_id,username,asset_id,user_prompt,agentCore_response):
    # This function can be used to update the chat history for a given session ID
    #check session id present in chat history or not 
    #update the {"role": "user", "content": user_prompt} and {"role": "assistant", "content": agentCore_response} together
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
                conversation.append({"role": "user", "content": user_prompt})
                conversation.append({"role": "assistant", "content": agentCore_response})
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
                            {"role": "user", "content": user_prompt},
                            {"role": "assistant", "content": agentCore_response}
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
