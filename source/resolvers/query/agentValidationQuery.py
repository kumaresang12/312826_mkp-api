import json

from services.manualAgentValidation import AgentValidation, MCPAgentValidation
from source.connector.database.postgresConnector import get_db_pool
from schemas.graphql.agentValidationSchema import AgentValidationResponseType


async def agent_validation(root, info, manifestFile, mcpConfigFile=None):
    try:
        content = await manifestFile.read()
        data = json.loads(content.decode("utf-8"))

        agent_name = data.get("agentName", "")
        agent_endpoint = data.get("deployment", {}).get("url", "")
        agent_usecases = data.get("useCases", [])

        pool = await get_db_pool()

        if not agent_name:
            raise ValueError("Agent name is required for validation.")

        if not agent_endpoint:
            raise ValueError("Agent endpoint URL is required for validation.")

        if mcpConfigFile:
            mcp_content = await mcpConfigFile.read()
            mcp_config = json.loads(mcp_content.decode("utf-8"))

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

        validator = AgentValidation(
            agent_endpoint=agent_endpoint,
            agent_name=agent_name,
            pool=pool
        )

        is_valid = await validator.validate_agent(agent_usecases)

        if is_valid:
            return AgentValidationResponseType(
                status_code=200,
                status_message="Agent is valid",
                valid_agent=True
            )

        return AgentValidationResponseType(
            status_code=400,
            status_message="Agent is invalid",
            valid_agent=False
        )

    except Exception as e:
        return AgentValidationResponseType(
            status_code=500,
            status_message=f"Error during validation: {str(e)}",
            valid_agent=False
        )