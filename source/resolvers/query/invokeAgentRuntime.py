import base64
import httpx
import json
import os
import requests
from langchain_openai import AzureChatOpenAI
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from services.AgentCoreService import invoke_agentCore_runtime 
from services.invoke_hosted_agents import invoke_hosted_agent
from services.VertexAIService import invoke_vertex_ai_runtime
from schemas.graphql.invokeAgentRuntimeSchema import InvokeAgentRuntimeOutputSchema,AgentRuntimeOutputDetails
from config.config import FOUNDRY_API_KEY
from services.agentAsMcpClient import agent_as_mcp_client
from services.languageTranslationService import get_agents
from services.a2aAgentClient import a2a_agent_client
from services.encryption.encryptionData import decrypt_key
from services.auth.check_kcrole_settings import check_roles_data_none
from services.auth.contibution_roles import REVIEWER, CONTRIBUTOR, ADMIN, USER
 

# =========================================
# COMMON HELPERS
# =========================================

def invoke_foundry_agent(agent_runtime_arn: str, agent_display_name: str, user_input: str, session_id: str = None, api_key: str = None) -> dict:
    """
    Invoke Microsoft Foundry hosted agent using Responses API.

    Args:
        agent_runtime_arn: The runtime ARN of the Foundry agent
        agent_display_name: Display name of the Foundry agent
        user_input: The user's input message
        session_id: Optional session ID for conversation continuity
        api_key: Foundry API key (optional, uses module-level FOUNDRY_API_KEY if not provided)

    Returns:
        Dict containing the agent response
    """
    print(f"execution of founry agent logic")
    foundry_agent_url = agent_runtime_arn

    # Use provided api_key or fall back to module-level FOUNDRY_API_KEY
    if not api_key:
        api_key = FOUNDRY_API_KEY

    foundry_agent_name = "".join(agent_display_name.lower().split()) if agent_display_name else agent_display_name

    headers = {
        "api-key": api_key,
        "Content-Type": "application/json"
    }

    # Build request body matching Foundry Responses API format (same as foundryttest.py)
    body = {
        "agent_reference": {
            "type": "agent_reference",
            "name": foundry_agent_name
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
    print("Fetching LLM configuration Details")
    db_pool = await get_db_pool()
    if isinstance(db_pool, DBConnectionError):
        raise Exception(str(db_pool.error))

    async with db_pool.acquire() as conn:
        llm_config = await conn.fetchrow(
            """
            SELECT model,endpoint,token
            FROM neump.llm_config
            WHERE model = 'gpt-5.2'
            """
        )

    if not llm_config:
        raise Exception("Azure OpenAI configuration not found in the database.")

    return llm_config


def initialize_azure_llm(llm_config):
    print("Initializing llm with config")
    endpoint = llm_config.get("endpoint")
    api_key_raw = llm_config.get("token")
    deployment_name = llm_config.get("model")

    if not endpoint or not api_key_raw or not deployment_name:
        raise Exception("Missing Azure OpenAI credentials")

    # Decrypt the token — falls back to raw value if decryption fails (plain-text)
    decrypted, ok = decrypt_key(api_key_raw)
    api_key = decrypted if ok else api_key_raw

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

            if chat_history:
                print("Existing chat history found, updating conversation.")
                conversation = chat_history['conversation']
                if isinstance(conversation, str):
                    conversation = json.loads(conversation)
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
        raise Exception("Failed to update chat history.")

def format_conversation(history: list[dict]) -> str:
    print("Formatting conversation history for prompt")
    """Format message history into a readable string."""
    if not history:
        return "(No prior conversation)"

    lines = []
    for msg in history:
        role = "User" if msg.get("role") == "user" else "Assistant"
        content = msg.get("content", "").strip()
        # Truncate very long messages to keep the prompt manageable
        if len(content) > 500:
            content = content[:500] + "..."
        lines.append(f"{role}: {content}")
    return "\n".join(lines)


async def fetch_chat_history(session_id):
    try:
        print("Fetching chat history")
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
        if record is None:
            return []
        conversation = record["conversation"]
        if conversation is None:
            conversation = []
        elif isinstance(conversation, str):
            conversation = json.loads(conversation)
        return conversation
    except Exception as e:
        raise Exception(f"failed to fetch chat history: {str(e)}")


def parse_json_response(response: str) -> list:
    print("Parsing JSON response from LLM")
    """Parse JSON from LLM response, handling common quirks."""
    cleaned = response.strip()

    # Strip markdown code fences if present
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1]  # remove first line
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]
        cleaned = cleaned.strip()

    return json.loads(cleaned)

async def generate_next_prompt(conversation_history, agent_details, turn_count):
    try:
        #Fetch Azure OpenAI credentials from Vault
        print("Fetching Azure OpenAI credentials from Vault...")
        llm_config = await fetch_llm_config()
        llm = initialize_azure_llm(llm_config)
        # Build prompt with agent context
        agent_name = agent_details.get("agent_name", "AI Assistant")
        capabilities = agent_details.get("capabilities", "general assistant")
        description = agent_details.get("description", "No description available.")


        # --- Stage-aware style hint ---
        if turn_count <= 1:
            style_hint = (
                "The conversation just started. Generate broad, introductory questions "
                "that help the user explore what this agent can do."
            )
        elif turn_count <= 4:
            style_hint = (
                "The conversation is underway. Generate deeper follow-up questions "
                "that build on specifics already discussed. Avoid repeating earlier topics."
            )
        else:
            style_hint = (
                "This is a mature conversation. Generate advanced, actionable questions — "
                "e.g. asking for deliverables, comparing options, applying concepts discussed, "
                "or exploring edge cases. Do not revisit basics."
            )

        # --- Format conversation history ---
        formatted_history = format_conversation(conversation_history)

        prompt = f"""You are {agent_name}, a {capabilities}.
                {description}

                Below is the recent conversation (most recent at the bottom):
                ---
                {formatted_history}
                ---

                Current conversation turn: {turn_count}

                {style_hint}

                Generate exactly 4 follow-up questions that the USER would naturally ask next.

                Rules:
                - Questions must advance the conversation, not rehash what's already covered
                - Include a MIX of question types:
                * One that digs deeper into a specific detail from the last response
                * One that asks for something practical (a template, checklist, example, or comparison)
                * One that pivots to a related but unexplored subtopic
                * One wildcard — surprising, creative, or challenging
                - Keep each question under 15 words
                - Do NOT repeat or rephrase anything the user has already asked in the conversation above
                - Return ONLY a JSON array of strings, no explanation or markdown

                Example output:
                ["Question 1", "Question 2", "Question 3", "Question 4"]"""

        system_prompt = (
                    "You are a question generator. You analyze conversations and produce "
                    "natural, context-aware follow-up questions. Respond with ONLY a JSON array."
                )        #Azure OpenAI API call
        response = invoke_custom_llm(llm, system_prompt, prompt)
        parsed = parse_json_response(response)
        if (
            isinstance(parsed, list)
            and 3 <= len(parsed) <= 4
            and all(isinstance(q, str) for q in parsed)
        ):
            return parsed

        return []

    except Exception as e:
        print(f"Error generating next prompts: {str(e)}")

        # fallback prompts
        return []

async def fetch_agent_authentication_details(agent_id,db_pool):
    # This function can be used to fetch the authentication details for a given agent from the database
    # based on the agent name or any other identifier available in the agent details
    print("Fetching authentication details for agent_id: ")
    if isinstance(db_pool, DBConnectionError):
        raise Exception(str(db_pool.error))
    async with db_pool.acquire() as conn:
        auth_details = await conn.fetchrow(
            """
            SELECT auth_type, username, password, client_id, client_secret, token_endpoint, token, client_scope
            FROM neump.agent_authentication
            WHERE agent_id   = $1
            """,
            agent_id
        )

        
        if not auth_details:
            raise Exception(f"No authentication details found for agent: {agent_id}")

        return auth_details

async def build_auth_header(auth_details: dict) -> dict:
    """Build the Authorization header dict from a neump.agent_authentication record.

    Follows official HTTP authentication standards:
    - bearer  : RFC 6750  — Authorization: Bearer <token>
    - api_key : de-facto  — X-API-Key: <token>
    - basic   : RFC 7617  — Authorization: Basic base64(username:password)
    - oauth   : RFC 6749 §4.4 — client_credentials grant → Authorization: Bearer <access_token>
    - jwt     : RFC 7519 + RFC 6750 — Authorization: Bearer <jwt_token> (or exchange if no token stored)
    """
    def _safe_decrypt(value: str) -> str:
        if not value:
            return value
        decrypted, ok = decrypt_key(value)
        return decrypted if ok else value

    auth_type = (auth_details.get("auth_type") or "").lower()
    print(f"Building auth header for auth_type: {auth_type}")
    # Decrypt all sensitive fields except token_endpoint and client_scope — falls back to raw value if decryption fails (plain-text)
    token = _safe_decrypt(auth_details.get("token") or "")
    password = _safe_decrypt(auth_details.get("password") or "")
    client_secret = _safe_decrypt(auth_details.get("client_secret") or "")
    username = _safe_decrypt(auth_details.get("username") or "")
    client_id = _safe_decrypt(auth_details.get("client_id") or "")
    scope = auth_details.get("client_scope") or ""

    if auth_type == "bearer":
        # RFC 6750: Bearer Token
        # Also include Ocp-Apim-Subscription-Key for Azure API Management endpoints
        return {
            "Authorization": f"Bearer {token}",
            "Ocp-Apim-Subscription-Key": token,
            "Accept": "application/json",
        }

    elif auth_type == "api_key":
        # De-facto standard: X-API-Key header (no RFC; widely adopted convention)
        return {
            "X-API-Key": token,
            "Accept": "application/json",
        }

    elif auth_type == "basic":
        # RFC 7617: HTTP Basic Authentication — credentials MUST be base64-encoded
        credentials = base64.b64encode(
            f"{username}:{password}".encode()
        ).decode()
        return {
            "Authorization": f"Basic {credentials}",
            "Accept": "application/json",
        }

    elif auth_type == "oauth":
        # RFC 6749 §4.4: Client Credentials Grant
        # POST client_id + client_secret to token_endpoint, receive access_token, send as Bearer
        token_data = {
            "grant_type": "client_credentials",
            "client_id": client_id,
            "client_secret": client_secret,
        }
        if scope:
            token_data["scope"] = scope
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                auth_details["token_endpoint"],
                data=token_data,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            resp.raise_for_status()
            access_token = resp.json()["access_token"]
        return {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
        }

    elif auth_type == "jwt":
        # RFC 7519 + RFC 6750: JWT is a token format, transmitted as a Bearer token
        # If the token is already stored in DB, use it directly
        if token:
            return {
                "Authorization": f"Bearer {token}",
                "Accept": "application/json",
            }
        # Otherwise exchange client credentials at the token endpoint (same as OAuth)
        token_data = {
            "grant_type": "client_credentials",
            "client_id": client_id,
            "client_secret": client_secret,
        }
        if scope:
            token_data["scope"] = scope
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                auth_details["token_endpoint"],
                data=token_data,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            resp.raise_for_status()
            access_token = resp.json()["access_token"]
        return {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
        }

    return {"Accept": "application/json"}

@check_roles_data_none(InvokeAgentRuntimeOutputSchema, USER, CONTRIBUTOR, REVIEWER, ADMIN)
async def runtime_invocation_handler(root,info,asset_id,agent_runtime_type,username,user_prompt,session_id,lang,extra_variables=None): 
    try:
        print("Runtime invocation handler called")
        generate_next_prompt_response = []
        if extra_variables is None:
            extra_variables = {}
        #fetch the agent runtime details from runtime registry based on asset id and agent runtime type
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))
        async with db_pool.acquire() as conn:
            agent_details = await conn.fetchrow(
                """
                SELECT agent_id, name, capabilities, description,agent_endpoint,runtime,agentasmcp,agent_type,a2a_compliant
                FROM neump.agent
                WHERE asset_id = $1
                """,
                asset_id
            )
            if not agent_details:
                raise Exception(f"No agent details found for asset_id: {asset_id}")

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

        agent_name = agent_details.get("name")
        capabilities = agent_details.get("capabilities")
        description = agent_details.get("description")
        agent_endpoint = agent_details.get("agent_endpoint")
        agent_as_mcp = agent_details.get("agentasmcp")
        agent_id = agent_details.get("agent_id")
        service = result.get("runtime_service")
        agent_type = agent_details.get("agent_type")
        agent_runtime = agent_details.get("runtime")
        a2a_compliant = agent_details.get("a2a_compliant")

        input_data = json.dumps({"prompt": user_prompt})
        runtime_session_id = session_id
        agent_response = ""
        mcp_input_required = None
        print(f"Service type from DB: ")


        #check the agent runtime type and call the respective invocation function
        if service == 'AWS_Bedrock_AgentCore':
            print("inside the AWS bed Rock agentcore Execution logic")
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
            
        elif service == 'Google_Vertex_AI':
            print("inside the Google Vertex AI agent invocation logic")
            agent_runtime_resource = agent_endpoint
            runtime_details = result.get("runtime_output_registration_details") or {}
            if isinstance(runtime_details, str):
                runtime_details = json.loads(runtime_details)
            gcp_project_id = runtime_details.get("project_id", "")
            gcp_region = result.get("region") or runtime_details.get("region", "us-east4")
            if not gcp_project_id:
                raise Exception("GCP project_id not found in runtime registry details for Google_Vertex_AI")
            response = invoke_vertex_ai_runtime(
                agent_runtime_name=agent_runtime_resource,
                input_data=input_data,
                project_id=gcp_project_id,
                region=gcp_region,
                runtime_session_id=runtime_session_id,
            )
            agent_response = response.get("output", "") if isinstance(response, dict) else str(response)
            if not agent_response and isinstance(response, dict):
                agent_response = json.dumps(response)
        
        elif service == 'Microsoft_Foundry':
            print("inside the Microsoft Foundry agent invocation logic")
            # Call the Microsoft Foundry agent invocation function
            agent_runtime_arn = agent_endpoint  # Assuming the ARN is stored in the agent_endpoint field    

            # Invoke Foundry agent (API key loaded from module-level FOUNDRY_API_KEY)
            foundry_response = invoke_foundry_agent(
                agent_runtime_arn=agent_runtime_arn,
                agent_display_name=agent_name,
                user_input=user_prompt,
                session_id=runtime_session_id,
                api_key=None  # Uses module-level FOUNDRY_API_KEY
            )

            agent_response = foundry_response["response"]


        elif service == 'External' and agent_as_mcp == False and a2a_compliant == False:
            print("inside the External agent invocation logic")
            ext_auth_headers = {}
            try:
                ext_auth = await fetch_agent_authentication_details(agent_id=agent_id, db_pool=db_pool)
                ext_auth_headers = await build_auth_header(dict(ext_auth))
                print(f"Built auth headers for external agent: {ext_auth_headers}")
            except Exception as auth_err:
                print(f"Warning: failed to build auth headers for external agent: {auth_err}")
                raise Exception(f"Authentication failed for external agent: {auth_err}")
            response = await invoke_hosted_agent(agent_endpoint, extra_variables, auth_headers=ext_auth_headers)
            agent_response = response if isinstance(response, str) else json.dumps(response)
        
        elif service == 'External' and  agent_as_mcp:
            agent_auth_details = await fetch_agent_authentication_details(agent_id=agent_id, db_pool=db_pool)
            auth_details = dict(agent_auth_details)
            agent_as_mcp_response = await agent_as_mcp_client(auth_details, agent_endpoint, session_id, user_prompt)
            agent_response = agent_as_mcp_response.get("response", "") if isinstance(agent_as_mcp_response, dict) else str(agent_as_mcp_response)
            mcp_input_required = agent_as_mcp_response.get("input_required") if isinstance(agent_as_mcp_response, dict) else None
        
        #a2a compliant agent invocation !!
        elif service == 'External' and a2a_compliant:
            print("inside the External A2A compliant agent invocation logic")
            agent_auth_details = await fetch_agent_authentication_details(agent_id=agent_id, db_pool=db_pool)
            auth_details = dict(agent_auth_details)
            a2a_response = await a2a_agent_client(auth_details, agent_endpoint, session_id, user_prompt, agent_id)
            agent_response = a2a_response.get("response", "") if isinstance(a2a_response, dict) else str(a2a_response)
            # Serialize structured responses (dict/list) to JSON string for downstream pipeline (translation, GraphQL schema)
            # if isinstance(agent_response, (dict, list)):
            #     agent_response = json.dumps(agent_response)
            print("Response from A2A agent client inside invoke funtion: ", agent_response)
            mcp_input_required = a2a_response.get("input_required") if isinstance(a2a_response, dict) else None
            print("A2A input required flag from A2A agent client inside invoke funtion: ", mcp_input_required)

        #this function is called when agent is deployed in same cluster so we have Below details for thsi type 
        elif service == 'Internal':
            print("inside the Internal agent invocation logic")
            if agent_type == 'source_code':
                print("Invoking source code agent with no authentication")
                # For source code agents, we assume no authentication is needed and the payload is just the user prompt and session ID.
                headers = {
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                }
                payload = {
                    "message": user_prompt,
                    "session_id": session_id,
                    "reset_session": False
                }
                try:
                    response = requests.post(
                        agent_endpoint,
                        headers=headers,
                        json=payload
                    )
                    print("response details : ",response)
                    response.raise_for_status()
                except requests.RequestException as exc:
                    return InvokeAgentRuntimeOutputSchema(
                        status_code=500,
                        status_message="Invocation failed",
                        data=AgentRuntimeOutputDetails(agent_response="Failed to get the response from server", next_prompt=[])
                    )

            else:
                print("Fetching authentication details for internal agent invocation")
                auth_details = await fetch_agent_authentication_details(agent_id=agent_id, db_pool=db_pool)
                headers = await build_auth_header(dict(auth_details))
                print(f"Built auth headers for internal agent: {headers}")
                
                # Using form-data style payload to match curl -F behavior.
                payload = {
                    "message": user_prompt,
                    "session_id": session_id
                }

                try:
                    response = requests.post(
                        agent_endpoint,
                        headers=headers,
                        data=payload
                    )
                    response.raise_for_status()
                except requests.RequestException as exc:
                    return InvokeAgentRuntimeOutputSchema(
                        status_code=500,
                        status_message="Invocation failed",
                        data=AgentRuntimeOutputDetails(agent_response="Failed to get the response from server", next_prompt=[])
                    )

            try:
                if agent_type == 'source_code':
                    agent_response = response.json().get('output')
                    generate_next_prompt_response = response.json().get('suggested_questions')
                    user_input_needed = response.json().get('needs_user_input')
                else:
                    agent_response = response.json().get('response')
            except ValueError:
                return InvokeAgentRuntimeOutputSchema(
                    status_code=500,
                    status_message="Invocation failed",
                    data=AgentRuntimeOutputDetails(agent_response="unable to parse response", next_prompt=[])
                )

            # Call the hosted agent invocation function here
            # pass

        elif service == 'Custom':
            print("Custom service invocation logic")
            llm_config = await fetch_llm_config()
            
            llm = initialize_azure_llm(llm_config)
            # Build prompt with agent context
            prompt = f"""
                You are {agent_name}, a {capabilities}.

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

        if not agent_response:
            raise Exception(f"No response received. Service type '{service}' may be unsupported or the agent returned an empty response.")


        if agent_type != 'source_code':
            chat_history = await fetch_chat_history(runtime_session_id)
            turn_count = len(chat_history)
            try:
                generate_next_prompt_response = await generate_next_prompt(chat_history[-10:], {"agent_name":agent_name , "capabilities": capabilities, "description": description}, turn_count=turn_count)
            except Exception as prompt_err:
                print(f"Warning: failed to generate next prompts (non-fatal): {str(prompt_err)}")
                generate_next_prompt_response = []

        if not (agent_as_mcp or a2a_compliant):
            #update the chat history with the user prompt and agent response
            update_chat_history_response = await update_chat_history(runtime_session_id,username,asset_id,user_prompt,agent_response)
        
        translating_data = [
            {
                "agent_response" : agent_response,
                "generate_next_prompt_response": generate_next_prompt_response
            }
        ]
        translating_fields = ["agent_response", "generate_next_prompt_response"]
        translated_data = await get_agents(translating_data, lang, translating_fields)
        agent_response = translated_data[0]["agent_response"]
        generate_next_prompt_response = translated_data[0]["generate_next_prompt_response"]

    
        return InvokeAgentRuntimeOutputSchema(
            status_code=200,
            status_message="Invocation successful",
            data=AgentRuntimeOutputDetails(agent_response=agent_response, next_prompt=generate_next_prompt_response, expected_format=json.dumps(mcp_input_required) if mcp_input_required else None)
        )
    except Exception as e:
        error_msg = str(e) or f"{type(e).__name__} - No details available"
        return InvokeAgentRuntimeOutputSchema(
            status_code=500,
            status_message="Invocation failed",
            data=AgentRuntimeOutputDetails(agent_response=f"Failed to invoke agent runtime. Error: {error_msg}", next_prompt=[], expected_format=None)
        )