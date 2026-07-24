import logging
from uuid import uuid4
from fastapi import logger
import httpx
from a2a.client import A2ACardResolver
from a2a.client.client import ClientConfig
from a2a.client.client_factory import ClientFactory
# from a2a.types import MessageSendParams, SendMessageRequest,Message
from a2a.types import (Message,TextPart,TaskStatusUpdateEvent,TaskArtifactUpdateEvent)
from a2a.utils.constants import AGENT_CARD_WELL_KNOWN_PATH
from fastmcp.client.transports import StreamableHttpTransport
from services.encryption.encryptionData import decrypt_key
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from services.a2aAgentClientLLM import decide
from services.a2aAgentSynopsClientLLM import SynopsActionType, decide_synops_agent,frame_synops_agent_response
from langchain_openai import AzureChatOpenAI
from services.agentAuthenticationServicegraphql import get_auth_by_agent_name
import json


async def fetch_chat_history(session_id):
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
    
async def save_chat_history(session_id, conversation):
    try:
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))
        async with db_pool.acquire() as connection:
            await connection.execute(
                """
                UPDATE neump.chat_history
                SET conversation = $1, updated_at = CURRENT_TIMESTAMP
                WHERE session_id = $2
                """,
                json.dumps(conversation),
                session_id
            )
        return "chat history saved successfully"
    except Exception as e:
        raise Exception(f"failed to save chat history: {str(e)}")
    
async def fetch_llm_config():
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


async def _build_mcp_transport(auth_details: dict, agent_url: str) -> StreamableHttpTransport:
    """Build a FastMCP StreamableHttpTransport with the correct auth per auth_type.

    Bearer/JWT  : auth=BearerAuth(token)           — RFC 6750
    OAuth       : client_credentials grant → BearerAuth(access_token) — RFC 6749 §4.4
    API Key     : headers={"X-API-Key": token}     — de-facto custom header
    Basic       : auth=httpx.BasicAuth(user, pass) — RFC 7617 via httpx.Auth interface
    """
    def _safe_decrypt(value: str) -> str:
        if not value:
            return value
        decrypted, ok = decrypt_key(value)
        return decrypted if ok else value
    pool = await get_db_pool()
    if isinstance(pool, DBConnectionError):
        raise Exception(str(pool.error))
    get_secret = await get_auth_by_agent_name(pool, auth_details.get("agent_name"))
    if not get_secret:
        raise Exception(f"No auth record found for agent: {auth_details.get('agent_name')}")
    print(get_secret)
    token = get_secret.get("token", "")
    client_secret = get_secret.get("client_secret", "")
    client_id = get_secret.get("client_id", "")
    username = get_secret.get("username", "")
    password = get_secret.get("password", "")
    auth_type = (auth_details.get("auth_type") or "").lower()
    scope = auth_details.get("client_scope") or ""
    httpx_factory = lambda **kwargs: httpx.AsyncClient(
        **kwargs,
        timeout=httpx.Timeout(60, read=120),
    )

    if auth_type in ("bearer", "jwt") and token:
        headers = {
            "Authorization": f"Bearer {token}",
            "content-type": "application/json",
            "Ocp-Apim-Subscription-Key": token,  # for Azure API Management
        }
        return headers

    elif auth_type in ("oauth", "jwt"):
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
        headers = {
            "Authorization": f"Bearer {access_token}",
            "content-type": "application/json",
        }
        return headers
        
    elif auth_type == "api_key":
        # FastMCP docs: use headers= for custom header schemes (no Authorization header)
        headers = {
            "X-API-Key": token,
            "content-type": "application/json",
        }
        return headers

    elif auth_type == "basic":
        headers = {
            "Authorization": f"Basic {httpx.BasicAuth(username=username, password=password)}",
            "content-type": "application/json",
        }
        return headers


    # No auth type recognised — connect without credentials
    return {
        "content-type": "application/json"
    }

async def a2a_agent_client(auth_details, agent_url, session_id, user_prompt,agent_id):
    print("Starting A2A agent client...")
    headers = await _build_mcp_transport(auth_details, agent_url)
    #call db and get the agent card input here 
    try:
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))
        async with db_pool.acquire() as conn:
            auth_details = await conn.fetchrow(
                """
                SELECT auth_type, username, password, client_id, client_secret, token_endpoint, token, client_scope,agentcard_endpoint
                FROM neump.agent_authentication
                WHERE agent_id   = $1
                """,
                agent_id
            )
            agent_details = await conn.fetchrow(
                """
                SELECT agent_id, name, capabilities, description,agent_endpoint,runtime,agentasmcp,agent_type,a2a_compliant
                FROM neump.agent
                WHERE agent_id = $1
                """,
                agent_id
            )
            non_compliant_agent = await conn.fetchrow(
                """
                SELECT agent_id, name, input_schema
                FROM neump.non_compliant_agent
                WHERE agent_id = $1
                """,
                agent_id
            )
    except Exception as e:
        raise Exception(f"failed to fetch agent details: {str(e)}")
    print("non compliant agent details: ", non_compliant_agent)
    base_url = agent_details["agent_endpoint"]
    agentcard_endpoint = auth_details.get("agentcard_endpoint") or AGENT_CARD_WELL_KNOWN_PATH
    agent_card_route = agentcard_endpoint.replace(base_url, "")
    async with httpx.AsyncClient(headers=headers,timeout=httpx.Timeout(connect=10.0,read=120.0,write=30,pool=10),follow_redirects=True) as httpx_client:
        try:
            print("Fetching agent card from A2A endpoint...")
            resolver = A2ACardResolver(
                httpx_client=httpx_client,
                base_url=base_url,
                agent_card_path = agent_card_route,
            )
            # Fetches from default public path
            agent_card = await resolver.get_agent_card()
            print('Successfully fetched public agent card')

        except Exception as e:
            raise RuntimeError('Failed to fetch the public agent card. Cannot continue.') from e
        
        chat_history = await fetch_chat_history(session_id)
        chat_history.append({"role": "user", "content": user_prompt})
        llmconfig = await fetch_llm_config()
        llm = initialize_azure_llm(llmconfig)
        agent_card_json_details = json.loads(agent_card.model_dump_json())
        #check synops 
        if not non_compliant_agent:
            decide_response = decide(agent_card=agent_card_json_details, chat_history=chat_history, llm=llm)
            print('LLM decision on next action:', decide_response)
            if decide_response.action == "call_agent" and decide_response.parts:
                print('--- inside agent Call ---')
                # part = decide_response.parts
                part = [p.dict() if hasattr(p, 'dict') else p for p in decide_response.parts]
                message = Message(
                    role='user',
                    parts=part,
                    message_id=uuid4().hex,
                )
                print("message for A2A client: ", message)
                client_factory = ClientFactory(config=ClientConfig(streaming=False, httpx_client=httpx_client))
                streaming_client = client_factory.create(agent_card)
                print('A2AClient initialized....')
                result = ""
                try:
                    async for event in streaming_client.send_message(request=message):
                        print("Event received: ", event)
                        if isinstance(event, Message):
                            text = " ".join(
                                p.root.text for p in event.parts if isinstance(p.root, TextPart)
                            )
                            result += text
                        elif isinstance(event, tuple):
                            task, update = event
                            if update is None:
                                print(f"[Task Created] id={task.id}, state={task.status.state.value}")
                                if task.status and task.status.message:
                                    text = " ".join(
                                        p.root.text for p in task.status.message.parts if isinstance(p.root, TextPart)
                                    )
                                    result += text
                                if task.artifacts:
                                        for artifact in task.artifacts:
                                            if artifact.parts:
                                                text = " ".join(
                                                    p.root.text for p in artifact.parts if isinstance(p.root, TextPart)
                                                )
                                                result += text
                            elif isinstance(update, TaskStatusUpdateEvent):
                                print(f"[Status Update] state={update.status.state.value}, final={update.final}")
                                if update.status.message:
                                    text = " ".join(
                                        p.root.text for p in update.status.message.parts if isinstance(p.root, TextPart)
                                    )
                                    result += text
                            elif isinstance(update, TaskArtifactUpdateEvent):
                                if update.artifact.parts:
                                    text = " ".join(
                                        p.root.text for p in update.artifact.parts if isinstance(p.root, TextPart)
                                    )
                                    result += text
                except httpx.TimeoutException:
                    raise Exception("Agent request timed out. Please try again later.")
                except httpx.ConnectError:
                    raise Exception("Unable to connect to the agent. Please try again later.")
                except Exception:
                    raise Exception("Agent encountered an unexpected error. Please try again later.")
                
                print(type(result))
                await save_chat_history(session_id, chat_history + [{"role": "agent", "content": result}])
                await streaming_client.close()
                return {"response": result, "input_required": None}
            elif decide_response.action == "respond_text":
                print('LLM decided to respond with text directly in the UI...')
                if decide_response.text_response is None:
                    decide_response.text_response = "Seems your question is irrelevant to the agent's capabilities. Please rephrase or ask something else."
                await save_chat_history(session_id, chat_history + [{"role": "agent", "content": decide_response.text_response}])
                return {"response": decide_response.text_response, "input_required": None}
            elif decide_response.action == "request_input":
                print('LLM decided to request more input from the user...')
                await save_chat_history(session_id, chat_history + [{"role": "agent", "content": decide_response.prompt_to_user}])
                return {
                    "response": decide_response.prompt_to_user,
                    "input_required": [f.model_dump() for f in decide_response.required_inputs] if decide_response.required_inputs else None
                }
        else:
            print("Execution started for non compliant agent")
            input_schema = non_compliant_agent["input_schema"]
            print(input_schema)
            decision = decide_synops_agent(
                    user_question = user_prompt,
                    input_schema = input_schema,
                    agent_card = agent_card_json_details,
                    chat_history = chat_history,
                    llm = llm
                )
            print("SynopsAgentDecision from LLM: ", decision)
            if decision.action == SynopsActionType.CALL_AGENT:
                print("All required fields are present. Calling agent with input structure...")
                # payload["input_structure"] = input_structure
                payload = None
                if isinstance(decision.input_structure, str):
                    payload = json.loads(decision.input_structure)
                else:
                    payload = decision.input_structure    
                response = await httpx_client.post(base_url, json=payload)
                print("Response status code after agent call :", response.status_code)
                #we have to iterate the result and append that value logic will write here 
                if response.status_code != 200:
                    return {"response": f"Agent call failed with status code {response.status_code}", "input_required": None}
                agent_response = None
                if isinstance(response.text, str):
                    agent_response = json.loads(response.text)
                else:
                    agent_response = response.text
                agent_response = agent_response['result']['artifacts'][0]['parts'][0]['text']
                agent_response = json.loads(agent_response)
                if agent_response['success'] == True:
                    print(" succeeded ... ")
                    #send this data to llm to frame this response
                    result = frame_synops_agent_response(agent_response['data'], user_prompt, llm)
                else:
                    print("failed with error .... ")
                    result = "Agent call failed with error: " + agent_response['error']
                chat_history.append({"role": "agent", "content": result})
                await save_chat_history(session_id, chat_history + [{"role": "agent", "content": decision.text_response}])
                return {"response": result, "input_required": None}
            elif decision.action == SynopsActionType.REQUEST_INPUT:
                print("Some required fields are missing. Requesting user for missing fields ....")          
                await save_chat_history(session_id, chat_history + [{"role": "agent", "content": decision.prompt_to_user}])
                return {"response": decision.prompt_to_user, "input_required": [f.model_dump() for f in decision.required_inputs] if decision.required_inputs else None}
            elif decision.action == SynopsActionType.RESPOND_TEXT:
                print("User question is irrelevant to agent capabilities. Responding with message ....")
                await save_chat_history(session_id, chat_history + [{"role": "agent", "content": decision.text_response}])
                return {"response": decision.text_response, "input_required": None}