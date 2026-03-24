import json

from langchain_openai import AzureChatOpenAI
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from services.AgentCoreService import invoke_agentCore_runtime 
from services.invoke_hosted_agents import invoke_hosted_agent
from schemas.graphql.invokeAgentRuntimeSchema import InvokeAgentRuntimeOutputSchema,AgentRuntimeOutputDetails

async def runtime_invocation_handler(root,info,asset_id,agent_runtime_type,username,user_prompt,session_id): 
    try:
        #fetch the agent runtime details from runtime registry based on asset id and agent runtime type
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

            agent_details = await conn.fetchrow(
                """
                SELECT name, capabilities, description
                FROM neump.agent
                WHERE asset_id = $1
                """,
                asset_id
            )
            if not agent_details:
                raise Exception(f"No agent details found for asset_id: {asset_id}")
            print("runtime registry agent table details : ",agent_details)

        agent_name = agent_details.get("name")  # default response if name is not present
        agent_type = agent_details.get("capabilities")
        description = agent_details.get("description")  # default response if description is not present
        
        input_data = json.dumps({"prompt": user_prompt})
        runtime_session_id = session_id  # Use the provided session ID

        #check the agent runtime type and call the respective invocation function
        if agent_runtime_type == 'AWS_Bedrock_AgentCore':
            aws_data = result.get('aws_bedrock_agentcore')
            if isinstance(aws_data, str):
                aws_data = json.loads(aws_data)

            agent_runtime_arn = aws_data.get('arn')
            region = aws_data.get('region')
        
            print(agent_runtime_arn)
            print("inside the AWS bed Rock agentcore function")
            response = invoke_agentCore_runtime(
                agent_runtime_arn=agent_runtime_arn,
                input_data=input_data,
                region=region,
                runtime_session_id=runtime_session_id,
                qualifier="DEFAULT"
            )
            
            print("AgentCore response : ",response)
            agent_response = response["response"]
            print(agent_response)

            #call the function that will generate the next prompt based on the agentCore response 
            generate_next_prompt_response = generate_next_prompt(agent_response, {"agent_name":agent_name , "agent_type": agent_type, "description": description})
            print(f"Next prompt generation response: {generate_next_prompt_response}")

            #update the chat history with the user prompt and agent response
            update_chat_history_response = await update_chat_history(runtime_session_id,username,asset_id,user_prompt,agent_response)
            print(f"Chat history after AI response update: {update_chat_history_response}")

        if agent_runtime_type == 'Google_Vertex_AI':
            # Call the Google Vertex AI invocation function here
            pass
        
        if agent_runtime_type == 'Azure_ChatGPT':
            # Call the Azure ChatGPT invocation function here
            pass
        if agent_runtime_type == 'hosted':
            # Call the hosted agent invocation function here
            await invoke_hosted_agent(agent_endpoint="https://kubernetescartridgefactory.gvsmb.com/error-analysis-agent/analyze-jenkins")
            pass

        if agent_runtime_type == 'Custom':
            # Call the Custom agent invocation function here
            pass

        return InvokeAgentRuntimeOutputSchema(
            status_code=200,
            status_message="Invocation successful",
            data=AgentRuntimeOutputDetails(agent_response=agent_response, next_prompt=generate_next_prompt_response)
        )
    except Exception as e:
        print(f"ERROR while invoking agent runtime: {str(e)}")
        return InvokeAgentRuntimeOutputSchema(
            status_code=500,
            status_message="Invocation failed",
            data=AgentRuntimeOutputDetails(agent_response="Failed to invoke agent runtime.", next_prompt=[])
        )


async def update_chat_history(runtime_session_id,username,asset_id,user_prompt,agent_response):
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
                conversation.append({"role": "user", "content": user_prompt})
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
                            {"role": "user", "content": user_prompt},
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


async def generate_next_prompt(agent_response, agent_details):
    try:
        #Fetch Azure OpenAI credentials from Vault
        print("Fetching Azure OpenAI credentials from Vault...")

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

        llm = AzureChatOpenAI(
            azure_endpoint=endpoint,
            api_key=api_key,
            azure_deployment=deployment_name,
            api_version=api_version,
            temperature=0,
            max_retries=2,
        )

        print("Initialized AzureChatOpenAI:", llm)

        if not endpoint or not api_key or not deployment_name:
            raise Exception("Missing Azure OpenAI credentials")

        # Build prompt with agent context
        agent_name = agent_details.get("agent_name", "AI Assistant")
        agent_type = agent_details.get("agent_type", "general assistant")
        description = agent_details.get("description", "No description available.")

        prompt = f"""
        You are {agent_name}, a {agent_type}.

        Based on the following response, generate 3 to 4 natural follow-up user questions 
        that help continue the conversation.
        details about agent :
        {description}
        Last user Response: 
        {agent_response}

        Rules:
        - Return only questions
        - Keep them short and natural
        - No explanations
        - Output as JSON list

        Example:
        ["Question 1", "Question 2", "Question 3"]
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
        
        return response  # max 4 prompts

    except Exception as e:
        print(f"Error generating next prompts: {str(e)}")

        # fallback prompts
        return [
            "Can you tell me more?",
            "What are the next steps?",
            "Can you explain this in detail?",
            "Is there anything else I should know?"
        ]