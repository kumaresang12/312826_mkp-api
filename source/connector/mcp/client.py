# connector/mcp/client.py

import os
from fastmcp import Client

def get_mcp_client():
    """
    Returns a new MCP client instance.
    A fresh instance will be created per request.
    """
    mcp_url = os.getenv("DB_MCP_URL")
    if not mcp_url:
        raise ValueError("DB_MCP_URL is not set in environment variables")

    return Client(mcp_url)

