import json
import os
import requests
from langchain_openai import AzureChatOpenAI
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from services.AgentCoreService import invoke_agentCore_runtime 
from services.invoke_hosted_agents import invoke_hosted_agent
from schemas.graphql.invokeAgentRuntimeSchema import InvokeAgentRuntimeOutputSchema,AgentRuntimeOutputDetails
from config.config import FOUNDRY_API_KEY


# =========================================
# COMMON HELPERS
# =========================================

def invoke_foundry_agent(agent_runtime_arn: str, agent_name: str, user_input: str, session_id: str = None, api_key: str = None) -> dict:
    """
    Invoke Microsoft Foundry hosted agent using Responses API.

    Args:
        agent_runtime_arn: The runtime ARN of the Foundry agent
        agent_name: Name of the Foundry agent
        user_input: The user's input message
        session_id: Optional session ID for conversation continuity
        api_key: Foundry API key (optional, uses module-level FOUNDRY_API_KEY if not provided)

    Returns:
        Dict containing the agent response
    """
    foundry_agent_url = agent_runtime_arn

    # Use provided api_key or fall back to module-level FOUNDRY_API_KEY
    if not api_key:
        api_key = FOUNDRY_API_KEY

    headers = {
        "api-key": api_key,
        "Content-Type": "application/json"
    }

    # Build request body matching Foundry Responses API format (same as foundryttest.py)
    body = {
        "agent_reference": {
            "type": "agent_reference",
            "name": agent_name
        },
        "store": False,
        "input": [
            {
                "type": "message",
                "role": "user",
                "content": [
                    {
                        "type": "input_text",
                        "text": user_input
                    }
                ]
            }
        ]
    }

    # Add session_id if provided
    if session_id:
        body["session_id"] = session_id

    # Make API request
    response = requests.post(
        foundry_agent_url,
        headers=headers,
        json=body,
        timeout=30
    )


    if response.status_code != 200:
        raise Exception(f"Foundry agent invocation failed: {response.text}")

    response_data = response.json()


    # Extract the agent response text (same as foundryttest.py)
    try:
        agent_response_text = response_data["output"][0]["content"][0]["text"]
    except (KeyError, IndexError) as e:
        agent_response_text = "Agent did not return a valid response"

    return {
        "response": agent_response_text,
        "response_id": response_data.get("id", ""),
        "status": response_data.get("status", ""),
        "full_response": response_data
    }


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

    return llm

def invoke_custom_llm(llm, system_prompt, prompt):
    messages = [
        ("system",system_prompt),
        ("human", prompt),
    ]

    result = llm.invoke(messages)

    content = result.content

    return content


async def update_chat_history(runtime_session_id,username,asset_id,user_prompt,agent_response):
    # This function can be used to update the chat history for a given session ID
    #check session id present in chat history or not 
    #update the {"role": "user", "content": user_prompt} and {"role": "assistant", "content": agent_response} together
    try:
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

async def fetch_agent_authentication_details(agent_id,db_pool):
    # This function can be used to fetch the authentication details for a given agent from the database
    # based on the agent name or any other identifier available in the agent details
    print("Fetching authentication details for agent_id: ", agent_id)
    if isinstance(db_pool, DBConnectionError):
        raise Exception(str(db_pool.error))
    async with db_pool.acquire() as conn:
        auth_details = await conn.fetchrow(
            """
            SELECT auth_type, username, password, client_id, client_secret, token_endpoint, token
            FROM neump.agent_authentication
            WHERE agent_id   = $1
            """,
            agent_id
        )

        
        if not auth_details:
            raise Exception(f"No authentication details found for agent: {agent_id}")

        return auth_details

async def runtime_invocation_handler(root,info,asset_id,agent_runtime_type,username,user_prompt,session_id): 
    try:
        #fetch the agent runtime details from runtime registry based on asset id and agent runtime type
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))
        async with db_pool.acquire() as conn:
            agent_details = await conn.fetchrow(
                """
                SELECT agent_id, name, capabilities, description,agent_endpoint,runtime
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
                SELECT runtime_name, runtime_type, cloud_provider, runtime_service, common_runtime_type, runtime_input_registration_details, runtime_output_registration_details
                FROM neump.runtime_configuration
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
        agent_id = agent_details.get("agent_id")
        service = result.get("runtime_service")


        input_data = json.dumps({"prompt": user_prompt})
        runtime_session_id = session_id


        #check the agent runtime type and call the respective invocation function
        if service == 'AWS_Bedrock_AgentCore':
            agent_runtime_arn = agent_endpoint
            region = "eu-central-1" 

            response = invoke_agentCore_runtime(
                agent_runtime_arn=agent_runtime_arn,
                input_data=input_data,
                region=region,
                runtime_session_id=runtime_session_id,
                qualifier="DEFAULT"
            )

            agent_response = response["response"]

            
        if service == 'Google_Vertex_AI':
            # Call the Google Vertex AI invocation function here
            pass

        
        if service == 'Microsoft_Foundry':
            # Call the Microsoft Foundry agent invocation function
            agent_runtime_arn = agent_endpoint  # Assuming the ARN is stored in the agent_endpoint field    

            # Invoke Foundry agent (API key loaded from module-level FOUNDRY_API_KEY)
            foundry_response = invoke_foundry_agent(
                agent_runtime_arn=agent_runtime_arn,
                agent_name=agent_name,
                user_input=user_prompt,
                session_id=runtime_session_id,
                api_key=None  # Uses module-level FOUNDRY_API_KEY
            )

            agent_response = foundry_response["response"]

        #this function is called when agent is deployed in same cluster so we have Below details for thsi type 
        if service == 'packaged_agent':
            print("inside hosted agent invocation logic")
            auth_details = await fetch_agent_authentication_details(agent_id=agent_id, db_pool=db_pool)
            print("Fetched authentication details from DB: ", auth_details)
            if auth_details['auth_type'] == 'oauth' or auth_details['auth_type'] == 'jwt':
                auth_details = {
                    "auth_type": auth_details['auth_type'],
                    "client_id": auth_details['client_id'],
                    "client_secret": auth_details['client_secret'],
                    "token_endpoint": auth_details['token_endpoint']
                }
                headers = {
                "Authorization": f"{auth_details['auth_type'].capitalize()} {auth_details['client_id']}:{auth_details['client_secret']}:{auth_details['token_endpoint']}",
                "Accept": "application/json",
                }

            if auth_details['auth_type'] == 'api_key' or auth_details['auth_type'] == 'bearer':
                auth_details = {
                    "auth_type": auth_details['auth_type'],
                    "token": auth_details['token']
                }
                headers = {
                    "Authorization": f"{auth_details['auth_type'].capitalize()} {auth_details['token']}",
                    "Accept": "application/json",
                }
            if auth_details['auth_type'] == 'basic':
                auth_details = {
                    "auth_type": auth_details['auth_type'],
                    "username": auth_details['username'],
                    "password": auth_details['password']
                }
                headers = {
                "Authorization": f"{auth_details['auth_type'].capitalize()} {auth_details['username']}:{auth_details['password']}",
                "Accept": "application/json",
                }
            print("Fetched authentication details: ", auth_details)
            
            
            # Using form-data style payload to match curl -F behavior.
            payload = {
                "message": "Hello",
                "session_id": session_id,
            }

            try:
                response = requests.post(
                    agent_endpoint,
                    headers=headers,
                    data=payload
                )
                print("response details : ",response)
                response.raise_for_status()
            except requests.RequestException as exc:
                return InvokeAgentRuntimeOutputSchema(
                    status_code=500,
                    status_message="Invocation failed",
                    data=AgentRuntimeOutputDetails(agent_response="Failed to get the response from server", next_prompt=[])
                )

            # Try JSON first; if response is not JSON, return raw text.
            # Raw response text: {'session_id': '019d37c9-26b4-75b1-950c-446523534bc8', 'response': "Hello! I can help you generate architecture diagrams for your code repository. Please provide the following details:\n\n1. **Repository URL (repo_url)**: The URL of your code repository.\n2. **Branch**: The branch you want to analyze.\n3. **Personal Access Token (PAT)**: Your access token for authentication.\n\nLet me know when you're ready!"}
            # ERROR while invoking agent runtime: Response.json() takes 1 positional argument but 2 were given

            try:
                print("Raw response text:", response.json())

                agent_response = response.json().get('response')
                print("agent response for the custom service:", agent_response)
            except ValueError:
                return InvokeAgentRuntimeOutputSchema(
                    status_code=500,
                    status_message="Invocation failed",
                    data=AgentRuntimeOutputDetails(agent_response="unable to parse response", next_prompt=[])
                )

            # Call the hosted agent invocation function here
            # pass

        if service == 'Custom':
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
            #call the function that will generate the next prompt based on the agentCore response 
        
        generate_next_prompt_response = generate_next_prompt(agent_response, {"agent_name":agent_name , "agent_type": agent_type, "description": description})

        #update the chat history with the user prompt and agent response
        update_chat_history_response = await update_chat_history(runtime_session_id,username,asset_id,user_prompt,agent_response)


    
        return InvokeAgentRuntimeOutputSchema(
            status_code=200,
            status_message="Invocation successful",
            data=AgentRuntimeOutputDetails(agent_response=agent_response, next_prompt=generate_next_prompt_response)
        )
    except Exception as e:
        return InvokeAgentRuntimeOutputSchema(
            status_code=500,
            status_message="Invocation failed",
            data=AgentRuntimeOutputDetails(agent_response="Failed to invoke agent runtime.", next_prompt=[])
        )