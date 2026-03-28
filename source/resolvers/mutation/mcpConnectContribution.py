import base64
import graphene
import requests
from graphene.types.generic import GenericScalar
from fastmcp import Client
from fastmcp.client.transports import SSETransport, StreamableHttpTransport, WSTransport

from schemas.graphql.mcpConnectContributionSchema import (
    McpConnectContributionData,
    McpConnectContributionOutput,
    McpConnectToolItem,
)


class McpConnectContribution(graphene.Mutation):
    class Arguments:
        mcp_name = graphene.String(required=True)
        url = graphene.String(required=True)
        transport = graphene.String(required=True)
        authentication_type = graphene.String(required=True)
        auth_details = GenericScalar(required=False)

    Output = McpConnectContributionOutput

    async def mutate(self, info, **kwargs):
        try:
            payload = kwargs
            url = (payload.get("url") or "").strip()
            transport = (payload.get("transport") or "").strip().lower()
            auth_type = (payload.get("authentication_type") or "none").strip().lower()
            auth_details = payload.get("auth_details") or {}

            if not url:
                return McpConnectContributionOutput(
                    status="failed",
                    status_message="MCP URL is required",
                    data=McpConnectContributionData(tool_details=[]),
                )

            headers = {}

            def _auth_value(*keys):
                for key in keys:
                    if isinstance(auth_details, dict) and auth_details.get(key):
                        return auth_details.get(key)
                return None

            if auth_type == "bearer":
                token = _auth_value("token", "token_env")
                header_name = _auth_value("header_name", "header") or "Authorization"
                prefix = _auth_value("prefix") or "Bearer"
                if not token:
                    raise ValueError("token is required for bearer authentication")
                headers[str(header_name)] = f"{prefix} {token}"
            elif auth_type == "basic":
                username = _auth_value("username", "username_env")
                password = _auth_value("password", "password_env")
                if not username or not password:
                    raise ValueError("username and password are required for basic authentication")
                basic_token = base64.b64encode(f"{username}:{password}".encode()).decode()
                headers["Authorization"] = f"Basic {basic_token}"
            elif auth_type == "api_key":
                key = _auth_value("api_key", "key_env")
                header_name = _auth_value("header_name", "header") or "x-api-key"
                if not key:
                    raise ValueError("api_key is required for api_key authentication")
                headers[str(header_name)] = str(key)
            elif auth_type == "custom":
                custom_headers = auth_details.get("headers", {}) if isinstance(auth_details, dict) else {}
                if not isinstance(custom_headers, dict):
                    raise ValueError("headers must be a JSON object for custom authentication")
                headers = {str(k): str(v) for k, v in custom_headers.items()}
            elif auth_type in ("oauth2", "oauth2.0", "oauth"):
                token_endpoint = auth_details.get("token_endpoint") if isinstance(auth_details, dict) else None
                client_id = _auth_value("client_id", "client_id_env")
                client_secret = _auth_value("client_secret", "client_secret_env")
                scopes = auth_details.get("scopes") if isinstance(auth_details, dict) else None

                if not token_endpoint or not client_id or not client_secret:
                    raise ValueError("token_endpoint, client_id and client_secret are required for oauth2 authentication")

                token_payload = {
                    "grant_type": "client_credentials",
                    "client_id": client_id,
                    "client_secret": client_secret,
                }

                if scopes:
                    token_payload["scope"] = " ".join(scopes) if isinstance(scopes, list) else str(scopes)

                token_response = requests.post(token_endpoint, data=token_payload, timeout=15)
                if token_response.status_code != 200:
                    raise ValueError(f"OAuth token request failed: {token_response.text}")

                token_json = token_response.json()
                access_token = token_json.get("access_token")
                if not access_token:
                    raise ValueError("OAuth token response does not contain access_token")

                headers["Authorization"] = f"Bearer {access_token}"
            elif auth_type != "none":
                raise ValueError(f"Unsupported authentication_type: {auth_type}")

            if transport in ("streamable-http", "http"):
                client_transport = StreamableHttpTransport(url, headers=headers or None)
            elif transport == "sse":
                client_transport = SSETransport(url, headers=headers or None)
            elif transport in ("ws", "websocket"):
                if headers:
                    raise ValueError("Custom headers are not supported for websocket transport")
                client_transport = WSTransport(url)
            else:
                raise ValueError(f"Unsupported transport type: {transport}")

            async with Client(client_transport) as client:
                tools = await client.list_tools()

            tool_details = [
                McpConnectToolItem(
                    name=getattr(tool, "name", ""),
                    description=getattr(tool, "description", None),
                    input_schema=getattr(tool, "inputSchema", None) or getattr(tool, "input_schema", None),
                    output_schema=getattr(tool, "outputSchema", None) or getattr(tool, "output_schema", None),
                )
                for tool in tools
            ]

            return McpConnectContributionOutput(
                status="success",
                status_message="MCP server tools fetched successfully",
                data=McpConnectContributionData(tool_details=tool_details),
            )

        except Exception as e:
            return McpConnectContributionOutput(
                status="failed",
                status_message=f"Unable to fetch MCP tools: {str(e)}",
                data=McpConnectContributionData(tool_details=[]),
            )
 

'''
mutation McpConnectContribution {
    mcpConnectContribution(
        mcpName: "<mcp_name>",
        url: "<mcp_url>",
        transport: "http",
        authenticationType: "oauth2",
        authDetails: {
            token_endpoint: "<token_endpoint>",
            client_id_env: "<client_id>",
            client_secret_env: "<client_secret>",
            scopes: []
        }
    ) {
        status
        statusMessage
        data {
            toolDetails {
                name
                description
                inputSchema
                outputSchema
            }
        }
    }
}
'''