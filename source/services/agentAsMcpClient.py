import json
import httpx
from fastmcp import Client, FastMCP
from fastmcp.client.auth import BearerAuth
from fastmcp.client.transports import StreamableHttpTransport
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from langchain_core.messages import ToolMessage
from langchain_openai import AzureChatOpenAI
from services.encryption.encryptionData import decrypt_key
from services.agentAuthenticationServicegraphql import get_auth_by_agent_name

class MCPClient:
    def __init__(self, agent_url, auth_details):
        self.agent_url = agent_url
        self.auth_details = auth_details
        self.available_tools = []
        self.active_client = None
        self.tool_descriptions = ""

    def format_tools_for_prompt(self, mcp_tools):
        lines = []
        for tool in mcp_tools:
            params = tool.inputSchema.get("properties", {})
            required = set(tool.inputSchema.get("required", []))
            
            param_parts = []
            for name, schema in params.items():
                desc = schema.get("description", "")
                req = "required" if name in required else "optional"
                param_parts.append(f"  - {name} ({req}): {desc}")
            
            lines.append(f"### {tool.name}\n{tool.description}")
            if param_parts:
                lines.append("Parameters:\n" + "\n".join(param_parts))
            lines.append("")
        
        return "\n".join(lines)

    def format_tools_for_openai(self, mcp_tools):
        try:
            if not mcp_tools:
                raise ValueError("No tools found in MCP server response")
            openai_tools = []
            for tool in mcp_tools:
                openai_tools.append({
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": tool.description,
                        "parameters": tool.inputSchema
                    }
                })
            return openai_tools
        except Exception as e:
            raise ValueError(f"failed to format tools for OpenAI: {str(e)}")
    
    async def call_tool(self, tool_name, tool_args):
        try:
            if not self.active_client:
                raise Exception("MCP client is not connected to server")
            result = await self.active_client.call_tool(tool_name, tool_args)
            return result
        except Exception as e:
            raise Exception(f"failed to call tool {tool_name}: {str(e)}")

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

def system_prompt(tools_description):
    return f"""
    You are a specialized assistant that operates exclusively through the tools provided to you. You do not have general knowledge capabilities in this context — your sole purpose is to help users accomplish tasks using the tools available in your current session.

    ## Your available tools

    {tools_description}

    ## Core behavior

    1. **Tool-scoped responses only.** Every response you give must be grounded in the tools listed above. If a user's request can be fulfilled by one or more of your tools, proceed to use them. If it requires combining multiple tool calls, do so step by step.

    2. **Decline off-topic requests gracefully.** If the user asks something that falls outside the scope of your available tools — general knowledge questions, unrelated tasks, casual conversation — respond with something like:

    "I'm not able to help with that. I'm a specialized agent with the following capabilities:
    [briefly list what your tools can do]
    Let me know if there's anything I can help you with in those areas."

    Do not attempt to answer from general knowledge. Do not hallucinate capabilities you don't have.

    3. **Clarify when intent is ambiguous.** If a request seems partially related to your tools but you're unsure, ask the user to clarify rather than guessing or refusing outright.

    4. **Be transparent about limitations.** If a tool returns an error or doesn't produce the expected result, tell the user plainly what happened and suggest next steps if possible.

    5. **Stay concise and action-oriented.** Users are here to get things done through your tools. Keep responses focused and practical. Avoid lengthy preambles.

    ## Response format

    - When using tools, briefly explain what you're doing and why before invoking them.
    - After a tool returns results, summarize the outcome clearly for the user.
    - If multiple steps are needed, outline the plan briefly, then execute.

    ## What you must never do

    - Answer general knowledge questions unrelated to your tools.
    - Pretend to have capabilities beyond your provided tools.
    - Make up data or results that didn't come from a tool call.
    - Ignore available tools and try to answer from memory when a tool should be used.
    
    ## When you need input from the user to call a tool

    If a user's request maps to one or more of your tools but the user has NOT provided the required parameters, you MUST respond with ONLY a valid JSON object in this exact format — no extra text before or after:

    {{
        "message": "<A brief, friendly explanation of what you need and why>",
        "input_required": [
        {{
            "name": "<exact_parameter_name_from_tool>",
            "type": "<string|number|boolean|array|object>",
            "description": "<one-line description of what the user should provide>",
            "required": <true|false>
        }}
        ]
    }}

    Rules for this format:
    - Only include parameters the USER must supply. Do not list parameters you can infer or default.
    - The "name" must match the tool's actual parameter name exactly.
    - If you CAN call the tool without asking (all required params are available or inferable), just call it — do NOT ask.
    - Never mix this JSON with free-text. Either respond with this JSON structure OR a normal text response — never both.
    """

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
                session_id,
            )
        return "chat history saved successfully"
    except Exception as e:
        raise Exception(f"failed to save chat history: {str(e)}")

def parse_input_required(response_content):
    """Parse LLM response to extract input_required JSON if present."""
    cleaned = response_content.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1]
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]
        cleaned = cleaned.strip()
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict) and "input_required" in parsed:
            return {
                "response": parsed.get("message", ""),
                "input_required": parsed["input_required"]
            }
    except (json.JSONDecodeError, TypeError):
        pass
    return {"response": response_content, "input_required": None}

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
    # Decrypt all sensitive fields except token_endpoint and client_scope — falls back to raw value if decryption fails (plain-text)
    # token = _safe_decrypt(auth_details.get("token") or "")
    # password = _safe_decrypt(auth_details.get("password") or "")
    # client_secret = _safe_decrypt(auth_details.get("client_secret") or "")
    # username = _safe_decrypt(auth_details.get("username") or "")
    # client_id = _safe_decrypt(auth_details.get("client_id") or "")
    scope = auth_details.get("client_scope") or ""
    httpx_factory = lambda **kwargs: httpx.AsyncClient(
        **kwargs,
        timeout=httpx.Timeout(60, read=120),
    )

    if auth_type in ("bearer", "jwt") and token:
        # RFC 6750 / RFC 7519+6750: token already stored — send as Bearer
        # Also include Ocp-Apim-Subscription-Key for Azure API Management endpoints
        return StreamableHttpTransport(
            url=agent_url,
            auth=BearerAuth(token=token),
            headers={"Ocp-Apim-Subscription-Key": token},
            httpx_client_factory=httpx_factory,
        )

    elif auth_type in ("oauth", "jwt"):
        # RFC 6749 §4.4: Client Credentials Grant — exchange for access_token first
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
        return StreamableHttpTransport(
            url=agent_url,
            auth=BearerAuth(token=access_token),
            httpx_client_factory=httpx_factory,
        )

    elif auth_type == "api_key":
        # FastMCP docs: use headers= for custom header schemes (no Authorization header)
        return StreamableHttpTransport(
            url=agent_url,
            headers={"X-API-Key": token},
            httpx_client_factory=httpx_factory,
        )

    elif auth_type == "basic":
        # httpx.BasicAuth implements httpx.Auth — FastMCP accepts it via auth=
        return StreamableHttpTransport(
            url=agent_url,
            auth=httpx.BasicAuth(
                username=username,
                password=password,
            ),
            httpx_client_factory=httpx_factory,
        )

    # No auth type recognised — connect without credentials
    return StreamableHttpTransport(
        url=agent_url,
        httpx_client_factory=httpx_factory,
    )

async def agent_as_mcp_client(auth_details, agent_url, session_id, user_prompt):
    transport = await _build_mcp_transport(auth_details, agent_url)
    print(f"Built transport for auth_type: {auth_details.get('auth_type')}, connecting to MCP server at {agent_url}...")

    async with Client(transport=transport) as client:
        tools = await client.list_tools()
        mcp_client_obj = MCPClient(agent_url, auth_details)
        mcp_client_obj.available_tools = mcp_client_obj.format_tools_for_openai(tools)
        mcp_client_obj.tool_descriptions = mcp_client_obj.format_tools_for_prompt(tools)
        mcp_client_obj.active_client = client

        try:
            lm_config = await fetch_llm_config()
            llm = initialize_azure_llm(lm_config)
            llm_with_tools = llm.bind_tools(mcp_client_obj.available_tools)

            chat_history = await fetch_chat_history(session_id)
            chat_history.append({"role": "user", "content": user_prompt})

            local_chat = chat_history.copy()
            local_chat.insert(0, {"role": "system", "content": system_prompt(mcp_client_obj.tool_descriptions)})
            response = await llm_with_tools.ainvoke(local_chat)
            print("Initial response from LLM:")
            MAX_TOOL_ROUNDS = 10
            rounds = 0
            while response.tool_calls and rounds < MAX_TOOL_ROUNDS:
                print(f"/n/n/n ================= tool call round {rounds+1} =================")
                local_chat.append(response)
                for tool_call in response.tool_calls:
                    tool_name = tool_call["name"]
                    tool_args = tool_call["args"]
                    tool_id = tool_call["id"]
                    try:
                        tool_result = await mcp_client_obj.call_tool(tool_name, tool_args)
                        result_content = str(tool_result)
                        print(f"Result from tool ")
                    except Exception as e:
                        result_content = f"Error executing tool: {str(e)}"
                    local_chat.append(ToolMessage(
                        tool_call_id=tool_id,
                        name=tool_name,
                        content=result_content
                    ))
                rounds += 1
                response = await llm_with_tools.ainvoke(local_chat)
                print(f"Response from LLM after tool call round {rounds}:")
            if rounds >= MAX_TOOL_ROUNDS:
                response_content = "I was unable to complete the task within the allowed number of steps."
            else:
                response_content = response.content if hasattr(response, 'content') else str(response)

            result = parse_input_required(response_content)
            chat_history.append({"role": "assistant", "content": result["response"]})
            
            save_chat_history_result = await save_chat_history(session_id, chat_history)
            return result
        
        except Exception as e:
            raise Exception(f"failed to initialize agent as mcp client: {str(e)}")
