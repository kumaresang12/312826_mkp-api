import json

from services.manualAgentValidation import AgentValidation, MCPAgentValidation
from connector.database.postgresConnector import get_db_pool
from schemas.graphql.agentValidationSchema import AgentValidationResponseType


async def agent_validation(root, info, manifestFile, mcpConfigFile=None):
    try:
        content = await manifestFile.read()
        data = json.loads(content.decode("utf-8"))
        agent_name = data.get("stepName") or data.get("agentName", "")
        deployment = data.get("deployment", {})

        service_endpoint = deployment.get("service_endpoint", {})
        agent_base_url = service_endpoint.get("base_url", "").rstrip("/")

        invocation_endpoint = deployment.get("invocation_endpoint", {})
        agent_route = invocation_endpoint.get("route", "/")

        if not isinstance(agent_route, str):
            agent_route = "/"

        if not agent_base_url:
            raise ValueError("Agent base URL is required for validation.")

        agent_endpoint = (
            agent_base_url
            if agent_route == "/"
            else f"{agent_base_url}/{agent_route.lstrip('/')}"
        )
        agent_usecases = data.get("useCases", [])
        pool = await get_db_pool()

        if not agent_name:
            raise ValueError("Agent name is required for validation.")

        if not agent_endpoint:
            raise ValueError("Agent endpoint URL is required for validation.")

        # Case 1: Explicit MCP config is provided
        if mcpConfigFile:
            mcp_validator = MCPAgentValidation(
                endpoint=agent_endpoint,
                agent_name=agent_name,
                pool=pool
            )

            result = await mcp_validator.validate_mcp_agent()

            if result.get("valid_agent"):
                return AgentValidationResponseType(
                    status_code=200,
                    status_message="MCP Agent is valid",
                    valid_agent=True
                )

            return AgentValidationResponseType(
                status_code=400,
                status_message=f"MCP Agent is invalid: {result.get('reason')}",
                valid_agent=False
            )

        # Case 2: Try normal REST/chat agent validation first
        validator = AgentValidation(
            agent_endpoint=agent_endpoint,
            agent_name=agent_name,
            pool=pool
        )

        is_valid = await validator.validate_agent(agent_usecases)

        if is_valid:
            return AgentValidationResponseType(
                status_code=200,
                status_message="Normal agent is valid",
                valid_agent=True
            )

        # Case 3: Normal validation failed, but error indicates JSON-RPC/MCP/A2A
        if validator.is_jsonrpc_error(validator.last_error):
            mcp_validator = MCPAgentValidation(
                endpoint=agent_endpoint,
                agent_name=agent_name,
                pool=pool
            )

            mcp_result = await mcp_validator.validate_mcp_agent()

            if mcp_result.get("valid_agent"):
                return AgentValidationResponseType(
                    status_code=200,
                    status_message="MCP/JSON-RPC agent is valid",
                    valid_agent=True
                )

            return AgentValidationResponseType(
                status_code=400,
                status_message=(
                    "JSON-RPC/A2A style agent detected, but MCP tools discovery failed. "
                    "Agent method/schema, A2A card, or MCP-compatible tools/list support is required."
                ),
                valid_agent=False
            )

        # Case 4: Neither normal nor MCP
        return AgentValidationResponseType(
            status_code=400,
            status_message=(
                f"Agent is invalid. Last error: {validator.last_error}"
            ),
            valid_agent=False
        )

    except Exception as e:
        return AgentValidationResponseType(
            status_code=500,
            status_message=f"Error during validation: {str(e)}",
            valid_agent=False
        )