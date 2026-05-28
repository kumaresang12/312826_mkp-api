import json
import os
import httpx

from openai import AzureOpenAI
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport

from services.agentAuthenticationServicegraphql import get_auth_by_agent_name


class BaseAuthMixin:
    async def apply_agent_authentication(self):
        auth_record = await get_auth_by_agent_name(self.pool, self.agent_name)

        if not auth_record:
            return

        try:
            auth_type = (auth_record.get("auth_type", "") or "").lower()

            if auth_type in ["jwt", "bearer"]:
                token = auth_record.get("token")
                if token:
                    self.headers["Authorization"] = f"Bearer {token}"

            elif auth_type == "api_key":
                token = auth_record.get("token")
                header_name = auth_record.get("header_name", "x-api-key")
                if token:
                    self.headers[header_name] = token

            elif auth_type == "oauth":
                from services.mcpValidatorService import fetch_oauth_token
                access_token = await fetch_oauth_token(auth_record)
                if access_token:
                    self.headers["Authorization"] = f"Bearer {access_token}"

        except Exception as e:
            print(f"[DEBUG] Auth fetch failed: {str(e)}")


class AgentValidation(BaseAuthMixin):
    def __init__(self, agent_endpoint: str, agent_name: str, pool):
        self.agent_endpoint = agent_endpoint
        self.agent_name = agent_name
        self.pool = pool
        self.headers = {"Content-Type": "application/json"}
        self.last_error = None

        self.api_key = os.getenv("AZURE_OPENAI_API_KEY")
        self.endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
        self.model = os.getenv("AZURE_OPENAI_MODEL", "genwizard-clientdemo-gpt4")
        self.api_version = os.getenv("AZURE_OPENAI_API_VERSION", "2024-02-01")

        self.client = AzureOpenAI(
            api_key=self.api_key,
            api_version=self.api_version,
            azure_endpoint=self.endpoint
        )

    def is_jsonrpc_error(self, error_text: str) -> bool:
        if not error_text:
            return False

        text = error_text.lower()

        indicators = [
            "jsonrpc",
            "json-rpc",
            "method",
            "invalid request",
            "missed fields",
            "missing fields",
            "extra fields",
            "-32600",
            "-32601",
            "initialize",
            "tools/list",
            "tools/call"
        ]

        return any(indicator in text for indicator in indicators)

    def format_message(self, usecases):
        system_message = """
You are an AI assistant responsible for generating a single generalized query for validating an AI agent.

Input:
A JSON object that may contain a `usecases` array.

Each use case may contain:
- title
- description

Your task:
1. If use cases are provided:
   - Analyze all use cases collectively.
   - Generate ONE concise and realistic user query that reflects the combined intent of the use cases.

2. If no use cases are provided or the array is empty:
   - Generate a generic operational query suitable for testing a general-purpose AI agent.

3. The generated query should:
   - Sound natural and realistic.
   - Be broad and operational in nature.
   - Encourage the target agent to provide a meaningful response.
   - Not mention testing, validation, evaluation, or use cases.

4. The generated query MUST instruct the target agent to respond STRICTLY in the following JSON format and ONLY with these keys:

{
  "agent_role": "",
  "approach": "",
  "final_response": ""
}

Rules:
- Return ONLY the generated query.
- No explanations.
- No markdown.
- No additional text.
- Generate only ONE query.
"""

        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_message},
                {
                    "role": "user",
                    "content": json.dumps({"usecases": usecases or []})
                }
            ],
            temperature=0.2,
        )

        return response.choices[0].message.content.strip()

    async def validate_agent(self, usecases=None):
        await self.apply_agent_authentication()

        # For now using static query.
        # Later you can replace this with:
        # message = self.format_message(usecases)

        message = (
            "Respond ONLY in valid JSON. "
            "Do not include markdown, explanation, or extra text. "
            "Use EXACTLY these keys and no other keys: "
            "agent_role, approach, final_response. "
            "The 'approach' field must be an array of steps. "
            "Describe what you can help with and how you solve tasks."
        )

        validation_query = {
            "message": message
        }

        try:
            async with httpx.AsyncClient(
                timeout=30,
                follow_redirects=True,
                verify=False
            ) as client:
                response = await client.post(
                    self.agent_endpoint,
                    headers=self.headers,
                    json=validation_query
                )

            if response.status_code >= 400:
                self.last_error = response.text
                print(
                    f"[DEBUG] Normal agent HTTP error: "
                    f"{response.status_code} {response.text}"
                )
                return False

            try:
                data = response.json()
            except Exception:
                self.last_error = response.text
                return False

            expected_keys = {
                "agent_role",
                "approach",
                "final_response"
            }

            if not isinstance(data, dict):
                self.last_error = "Response is not a JSON object"
                return False

            if set(data.keys()) != expected_keys:
                self.last_error = f"Invalid response keys: {list(data.keys())}"
                return False

            if not isinstance(data["agent_role"], str) or not data["agent_role"].strip():
                self.last_error = "agent_role is missing or invalid"
                return False

            if not isinstance(data["approach"], list) or not data["approach"]:
                self.last_error = "approach must be a non-empty array"
                return False

            if not isinstance(data["final_response"], str) or not data["final_response"].strip():
                self.last_error = "final_response is missing or invalid"
                return False

            return True

        except Exception as e:
            self.last_error = str(e)
            print(f"[DEBUG] Normal agent validation failed: {str(e)}")
            return False


class MCPAgentValidation(BaseAuthMixin):
    def __init__(self, endpoint: str, agent_name: str, pool):
        self.endpoint = endpoint
        self.agent_name = agent_name
        self.pool = pool
        self.headers = {
            "Content-Type": "application/json"
        }

    async def validate_mcp_agent(self):
        await self.apply_agent_authentication()

        timeout = httpx.Timeout(
            connect=5,
            read=30,
            write=30,
            pool=5
        )

        def client_factory(**kwargs):
            return httpx.AsyncClient(
                headers={
                    **self.headers,
                    "Accept": "application/json, text/event-stream"
                },
                timeout=timeout,
                verify=False,
                follow_redirects=True
            )

        try:
            transport = StreamableHttpTransport(
                url=self.endpoint,
                httpx_client_factory=client_factory
            )

            async with Client(transport) as client:
                await client.initialize()

                tools = await client.list_tools()

                if not tools:
                    return {
                        "valid_agent": False,
                        "agent_type": "mcp",
                        "reason": "MCP initialized but no tools found",
                        "tools": []
                    }

                normalized_tools = []

                for tool in tools:
                    normalized_tools.append({
                        "name": getattr(tool, "name", None),
                        "description": getattr(tool, "description", None),
                        "input_schema": (
                            getattr(tool, "inputSchema", None)
                            or getattr(tool, "input_schema", None)
                        )
                    })

                valid_tools = [
                    tool for tool in normalized_tools
                    if tool.get("name")
                ]

                if not valid_tools:
                    return {
                        "valid_agent": False,
                        "agent_type": "mcp",
                        "reason": "MCP tools found, but tool names are missing",
                        "tools": normalized_tools
                    }

                return {
                    "valid_agent": True,
                    "agent_type": "mcp",
                    "reason": "MCP server initialized successfully and exposed tools",
                    "tool_count": len(normalized_tools),
                    "tools": normalized_tools
                }

        except Exception as e:
            print(f"[DEBUG] MCP validation failed: {str(e)}")
            return {
                "valid_agent": False,
                "agent_type": "mcp_or_jsonrpc",
                "reason": str(e),
                "tools": []
            }