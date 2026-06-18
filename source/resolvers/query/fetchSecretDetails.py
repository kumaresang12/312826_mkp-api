
import os
from fastmcp import Client
from schemas.graphql.fetchSecretDetailsSchema import SecretOutputSchema


async def fetch_secret_details(root, info, secret_name):
    """
    Fetches the details of a secret by its name.

    Args:
        root: The root object (not used in this resolver).
        info: The GraphQL resolve info (not used in this resolver).
        secret_name: The name of the secret to fetch details for.

    Returns:
        An instance of SecretOutputSchema containing the details of the secret, or None if not found.
    """
    # Placeholder implementation - replace with actual logic to fetch secret details
    # For example, you might query a database or an external service here.
    mcp_url = os.getenv("SECRET_STORE_MCP_URL")
    if not mcp_url:
        raise ValueError("SECRET_STORE_MCP_URL environment variable is not set")
    try:
        async with Client(f"{mcp_url}") as client:
            response = await client.call_tool(
                "fetch_secrets",
                {
                   "name": secret_name
                },
            )

            if response.structured_content.get("status_code") == 200:
                return SecretOutputSchema(
                success=True,
                message="Secret retrieved from AWS Secrets Manager via MCP.",
                secret_name=secret_name,
                data=response.structured_content.get("secret_details"),
            )
            else:
                return SecretOutputSchema(
                success=False,
                message=response.structured_content.get("message"),
                secret_name=secret_name,
                data=None,
            )
    except Exception as e:
        print(f"Error fetching secret details: {e}")
        return SecretOutputSchema(
            success=False,
            message=str(e),
            secret_name=secret_name,
            data=None,
        )