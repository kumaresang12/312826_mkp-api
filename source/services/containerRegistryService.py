import os
import logging
from fastmcp import Client

logger = logging.getLogger(__name__)

# The Kubernetes Service DNS for the registry-tester MCP pod.
# Override via REGISTRY_TESTER_MCP_URL env-var for other environments.
REGISTRY_TESTER_MCP_URL = os.getenv(
    "REGISTRY_TESTER_MCP_URL",
    "http://registry-tester-mcp:8000/sse"
)


def _extract_text(result) -> str:
    """
    Extract the plain-text string from an MCP tool call response.
    fastmcp returns a list of TextContent objects; each has a .text attribute.
    """
    if isinstance(result, list) and result:
        first = result[0]
        if hasattr(first, "text"):
            return first.text
        if isinstance(first, dict):
            return first.get("text", str(first))
    return str(result)


async def call_test_registry_connectivity(
    registry_server: str,
    username: str,
    password: str,
) -> str:
    """Calls the test_registry_connectivity tool on the MCP server."""
    logger.info("MCP call: test_registry_connectivity -> %s", registry_server)
    async with Client(REGISTRY_TESTER_MCP_URL) as client:
        result = await client.call_tool(
            "test_registry_connectivity",
            {
                "registry_server": registry_server,
                "username": username,
                "password": password,
            },
        )
        return _extract_text(result)


async def call_test_image_pull(
    registry_server: str,
    username: str,
    password: str,
    image_name: str,
    image_tag: str,
) -> str:
    """Calls the test_image_pull tool on the MCP server."""
    logger.info("MCP call: test_image_pull -> %s/%s:%s", registry_server, image_name, image_tag)
    async with Client(REGISTRY_TESTER_MCP_URL) as client:
        result = await client.call_tool(
            "test_image_pull",
            {
                "registry_server": registry_server,
                "username": username,
                "password": password,
                "image_name": image_name,
                "image_tag": image_tag,
            },
        )
        return _extract_text(result)


async def call_test_image_push(
    registry_server: str,
    username: str,
    password: str,
    image_name: str,
    image_tag: str,
) -> str:
    """Calls the test_image_push tool on the MCP server."""
    logger.info("MCP call: test_image_push -> %s/%s:%s", registry_server, image_name, image_tag)
    async with Client(REGISTRY_TESTER_MCP_URL) as client:
        result = await client.call_tool(
            "test_image_push",
            {
                "registry_server": registry_server,
                "username": username,
                "password": password,
                "image_name": image_name,
                "image_tag": image_tag,
            },
        )
        return _extract_text(result)
