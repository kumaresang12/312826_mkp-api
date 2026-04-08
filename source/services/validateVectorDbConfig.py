import os
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport
from services.milvus_mcp_client import MilvusMCPClient
from typing import List

#MCP_URL = "http://custom-milvus-mcp.mcp.svc.cluster.local:8000/messages/"
MCP_URL = os.getenv("MILVUS_MCP_URL")

async def validate_milvus(
    host: str,
    port: int,
    username: str,
    password: str,
) -> List[dict]:

    operations = []

    async def run_op(name, tool, params=None, success_message="Success"):
        """
        Executes a single MCP tool call and records result.
        This does NOT raise validation errors — it records them.
        """

        try:
            full_params = {
                "host": host,
                "port": port,
                "username": username,
                "password": password,
            }

            if params:
                full_params.update(params)

            await mcp.call(tool, full_params)

            operations.append({
                "name": name,
                "success": True,
                "message": success_message,
            })
            return True

        except Exception as exc:
            operations.append({
                "name": name,
                "success": False,
                "message": f"{name} failed: {str(exc)}",
            })
            return False

    try:
        async with Client(StreamableHttpTransport(MCP_URL)) as client:
            mcp = MilvusMCPClient(client)

            collection_name = "validation_collection"

            # 1️⃣ Validate connection first
            connection_ok = await run_op(
                name="validate_connection",
                tool="milvus_validate_connection",
                success_message="Connection validated successfully.",
            )

            # If connection fails (likely wrong credentials), stop here.
            if not connection_ok:
                return operations

            # 2️⃣ Create collection
            await run_op(
                name="create_collection",
                tool="milvus_create_collection",
                params={"name": collection_name, "dimension": 1536},
                success_message=f"Collection '{collection_name}' created successfully.",
            )

            # 3️⃣ Insert sample record
            await run_op(
                name="insert_value",
                tool="milvus_insert_value",
                params={
                    "collection_name": collection_name,
                    "value": "hello world",
                },
                success_message="Sample record inserted successfully.",
            )

            # 4️⃣ List collections
            await run_op(
                name="list_collections",
                tool="milvus_list_collections",
                success_message="Collections listed successfully.",
            )

            # 5️⃣ Drop collection
            await run_op(
                name="drop_collection",
                tool="milvus_drop_collection",
                params={"name": collection_name},
                success_message=f"Collection '{collection_name}' dropped successfully.",
            )

        return operations

    except Exception as exc:
        # This is a REAL system failure (network crash, service unavailable, etc.)
        raise RuntimeError(f"Unexpected system error: {str(exc)}")

