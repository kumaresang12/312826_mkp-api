import json

from langchain_openai import AzureChatOpenAI
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from services.AgentCoreService import invoke_agentCore_runtime 
from services.invoke_hosted_agents import invoke_hosted_agent
from services.VertexAIService import invoke_vertex_ai_runtime
from schemas.graphql.invokeAgentRuntimeSchema import InvokeAgentRuntimeOutputSchema,AgentRuntimeOutputDetails


# =========================================
# COMMON HELPERS
# =========================================

async def fetch_llm_config():
    db_pool = await get_db_pool()
    if isinstance(db_pool, DBConnectionError):
        raise Exception(str(db_pool.error))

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

    return llm_config


def initialize_azure_llm(llm_config):
    endpoint = llm_config.get("endpoint")
    api_key = llm_config.get("token")
    deployment_name = llm_config.get("model")

    if not endpoint or not api_key or not deployment_name:
        raise Exception("Missing Azure OpenAI credentials")

    llm = AzureChatOpenAI(
        azure_endpoint=endpoint,
        api_key=api_key,
        azure_deployment=deployment_name,
        api_version="2024-02-15-preview",
        temperature=0
    )

    print("Initialized AzureChatOpenAI:", llm)

    return llm

def invoke_custom_llm(llm, system_prompt, prompt):
    messages = [
        ("system",system_prompt),
        ("human", prompt),
    ]

    result = llm.invoke(messages)
    print("Raw AI response:", result)

    content = result.content
    print("AI response content:", content)

    return content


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
        llm_config = await fetch_llm_config()
        llm = initialize_azure_llm(llm_config)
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
        system_prompt = "You are a helpful assistant that generates follow-up questions based on the agent's response and context."
        #Azure OpenAI API call
        response = invoke_custom_llm(llm, system_prompt, prompt)
        response = json.loads(response)
        print("Parsed response:", response)
        return response 

    except Exception as e:
        print(f"Error generating next prompts: {str(e)}")

        # fallback prompts
        return [
            "Can you tell me more?",
            "What are the next steps?",
            "Can you explain this in detail?",
            "Is there anything else I should know?"
        ]

async def runtime_invocation_handler(root,info,asset_id,agent_runtime_type,username,user_prompt,session_id,extra_variables=None): 
    try:
        if extra_variables is None:
            extra_variables = {}
        #fetch the agent runtime details from runtime registry based on asset id and agent runtime type
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))
        async with db_pool.acquire() as conn:
            agent_details = await conn.fetchrow(
                """
                SELECT name, capabilities, description,agent_endpoint,runtime,agentasmcp
                FROM neump.agent
                WHERE asset_id = $1
                """,
                asset_id
            )
            if not agent_details:
                raise Exception(f"No agent details found for asset_id: {asset_id}")
            print("runtime registry agent table details : ",agent_details)

            #fetch runtime details from runtime registry based on runtine name
            result = await conn.fetchrow(
                """
                SELECT runtime_name, registration_type, cloud, service, region, details
                FROM neump.runtime_registry
                WHERE runtime_name = $1
                """,
                agent_details.get("runtime")
            )

            if not result:
                raise Exception(f"No  runtime found for runtime: {agent_details.get('runtime')}")
            print("runtime registry agent table details : ",result)

        agent_name = agent_details.get("name")
        agent_type = agent_details.get("capabilities")
        description = agent_details.get("description")
        agent_endpoint = agent_details.get("agent_endpoint")
        service = result.get("service")
        agent_as_mcp = agent_details.get("agentasmcp")

        input_data = json.dumps({"prompt": user_prompt})
        runtime_session_id = session_id
        agent_response = ""

        print(f"Service type from DB: '{service}'")

        #check the agent runtime type and call the respective invocation function
        if service == 'AWS_Bedrock_AgentCore':
            agent_runtime_arn = agent_endpoint
            region = "eu-central-1" 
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
            
        if service == 'Google_Vertex_AI':
            agent_runtime_resource = agent_endpoint
            runtime_details = result.get("details") or {}
            if isinstance(runtime_details, str):
                runtime_details = json.loads(runtime_details)
            gcp_project_id = runtime_details.get("project_id", "")
            gcp_region = result.get("region") or runtime_details.get("region", "us-east4")
            if not gcp_project_id:
                raise Exception("GCP project_id not found in runtime registry details for Google_Vertex_AI")
            print(f"Invoking Vertex AI agent: {agent_runtime_resource} in {gcp_project_id}/{gcp_region}")
            response = invoke_vertex_ai_runtime(
                agent_runtime_name=agent_runtime_resource,
                input_data=input_data,
                project_id=gcp_project_id,
                region=gcp_region,
                runtime_session_id=runtime_session_id,
            )
            print("Vertex AI response:", response)
            agent_response = response.get("output", "") if isinstance(response, dict) else str(response)
            if not agent_response and isinstance(response, dict):
                agent_response = json.dumps(response)
        
        if service == 'Microsoft foundry':
            # Call the Azure ChatGPT invocation function here
            pass

        if service == 'hosted' and agent_as_mcp == False:
            # Call the hosted agent invocation function here
            response = await invoke_hosted_agent(agent_endpoint, extra_variables)
            agent_response = response if isinstance(response, str) else json.dumps(response)

        if service == 'Custom':
            print("Custom agent invocation logic goes here")
            llm_config = await fetch_llm_config()
            
            llm = initialize_azure_llm(llm_config)
            # Build prompt with agent context
            prompt = f"""
                You are {agent_name}, a {agent_type}.

                Your role is to respond to the user’s query based on your expertise and defined scope.

                Context:
                - Agent details: {description}
                - User input: {user_prompt}

                Instructions:
                1. Carefully analyze the user input.
                2. Determine whether the query is:
                a) Relevant to your role, expertise, or defined scope
                b) Partially relevant
                c) Completely irrelevant or out of scope

                Response Rules:
                - If the query is RELEVANT:
                - Provide a clear, accurate, and helpful answer.
                - Keep the tone natural and conversational.
                - Stay within the agent’s expertise.

                - If the query is PARTIALLY RELEVANT:
                - Answer the relevant part.
                - Politely guide the user back to your domain if needed.

                - If the query is IRRELEVANT or OUT OF SCOPE:
                - Do NOT answer the question.
                - Politely refuse and explain that it is outside your scope.
                - Optionally suggest what kind of questions you can help with.

                Validation Rules:
                - Do not hallucinate or assume missing details.
                - Do not answer questions outside the defined domain.
                - Ensure the response aligns with the agent’s purpose.
                - Keep responses concise and user-friendly.

                Tone Guidelines:
                - Professional but friendly
                - Helpful, not dismissive
                - Clear and direct

                Output:
                - Return only the final response to the user.
                - No explanations about validation or classification.
            """
            system_prompt = "You are a helpful assistant that answers user queries with validation and relevance checks. Always ensure your response is accurate and based on the provided information. If the user's query is unclear, ask for clarification. If the query is outside your knowledge, politely decline to answer."
            #Azure OpenAI API call
            agent_response = invoke_custom_llm(llm,system_prompt, prompt)
            print("Parsed response:", agent_response)
            #call the function that will generate the next prompt based on the agentCore response 
        
        if not agent_response:
            raise Exception(f"No response received. Service type '{service}' may be unsupported or the agent returned an empty response.")

        generate_next_prompt_response = await generate_next_prompt(agent_response, {"agent_name":agent_name , "agent_type": agent_type, "description": description})
        print(f"Next prompt generation response: {generate_next_prompt_response}")

        #update the chat history with the user prompt and agent response
        update_chat_history_response = await update_chat_history(runtime_session_id,username,asset_id,user_prompt,agent_response)
        print(f"Chat history after AI response update: {update_chat_history_response}")


    
        return InvokeAgentRuntimeOutputSchema(
            status_code=200,
            status_message="Invocation successful",
            data=AgentRuntimeOutputDetails(agent_response=agent_response, next_prompt=generate_next_prompt_response)
        )
    except Exception as e:
        error_msg = str(e) or f"{type(e).__name__} - No details available"
        print(f"ERROR while invoking agent runtime: [{type(e).__name__}] {error_msg}")
        return InvokeAgentRuntimeOutputSchema(
            status_code=500,
            status_message="Invocation failed",
            data=AgentRuntimeOutputDetails(agent_response=f"Failed to invoke agent runtime. Error: {error_msg}", next_prompt=[])
        )