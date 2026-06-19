
import os
import json

from fastapi import logger
from fastmcp import Client
from schemas.graphql.fetchSecretDetailsSchema import SecretOutputSchema
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from config.config import (ENVIRONMENT)



def extract_secret_by_auth_type(auth_type: str, secret_data: dict, db_headers=None,token_endpoint: str = None, scope: str = None) -> dict:
    """
    Extracts relevant fields from the secret data based on the authentication type. Supports token-based, OAuth, and basic authentication types. If the auth type is unrecognized, returns all fields from the secret.
    """
    result = dict(secret_data)
    auth_normalised = (auth_type or "").lower().replace(" ", "_").replace("-", "_")
    if auth_normalised in ("oauth", "oauth2") and token_endpoint:
        result["token_endpoint"] = token_endpoint
    if auth_normalised in ("oauth", "oauth2") and scope:
        result["scope"] = scope

    # Strip None values from secret fields
    result = {k: v for k, v in result.items() if v is not None}

    # Always include headers — parsed dict if present in DB, else None
    parsed_headers = None
    if db_headers:
        try:
            extra = json.loads(db_headers) if isinstance(db_headers, str) else db_headers
            if isinstance(extra, dict):
                parsed_headers = extra
        except (json.JSONDecodeError, TypeError):
            logger.warning("Could not parse db_headers value: %s", db_headers)

    result["headers"] = parsed_headers

    return result


async def fetch_secret_details(root, info, contributionId):
    """
    Fetches secret details for a given contribution ID from the database and retrieves the corresponding secret from AWS Secrets Manager via MCP.
    """
    try:
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception("Database connection failed")

        async with db_pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT 
                    a.agent_id,
                    a.asset_id,
                    a.contribution_id,
                    a.name,
                    a.agent_endpoint,
                    a.is_publish,
                    a.is_active,
                    aa.agent_authentication_id,
                    aa.auth_type,
                    aa.username,
                    aa.client_id,
                    aa.token_endpoint,
                    aa.token,
                    aa.headers,
                    aa.client_scope,
                    aa.agentcard_endpoint
                FROM neump.agent a
                LEFT JOIN neump.agent_authentication aa
                    ON aa.agent_id = a.agent_id
                WHERE a.contribution_id = $1
                ORDER BY a.agent_id;
                """,
                contributionId
            )

        if not row:
            raise Exception("Agent Details  not found")
    except Exception as e:
        if str(e) in ("Database connection failed", "Agent Details  not found"):
            raise
        logger.error("Failed to fetch agent details: %s", e, exc_info=True)
        raise Exception("Failed to fetch agent details for the given contribution id")
    
    agent_authentication_id = row['agent_authentication_id']
    auth_type  = row["auth_type"]
    db_headers = row["headers"]
    token_endpoint = row["token_endpoint"]
    scope = row["client_scope"]
    secret_name = f"riaimkp/{ENVIRONMENT}/agent/authentication/{agent_authentication_id}"
    print(secret_name)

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
                raw_data      = response.structured_content.get("data") or {}
                filtered_data = extract_secret_by_auth_type(auth_type, raw_data, db_headers, token_endpoint, scope)
                return SecretOutputSchema(
                success=True,
                message="Secret retrieved from AWS Secrets Manager via MCP.",
                data=filtered_data,
            )
            else:
                return SecretOutputSchema(
                success=False,
                message=response.structured_content.get("message"),
                data=None,
            )
    except Exception as e:
        print(f"Error fetching secret details: {e}")
        return SecretOutputSchema(
            success=False,
            message=str(e),
            data=None,
        )