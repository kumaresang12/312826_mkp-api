# services/dbconnectionservice.py

import json
import logging
import os
from connector.mcp.client import get_mcp_client

logger = logging.getLogger(__name__)

TEST_TABLE = "neump.testconnection"


# ============================================================
# 🔎 MCP Result Parser
# ============================================================

def _parse_mcp_result(result):
    """
    Convert MCP TextContent response to Python dict/list
    """
    if not result or not result.content:
        return []

    text = result.content[0].text
    if not text:
        return []

    try:
        return json.loads(text)
    except Exception as e:
        logger.error(f"MCP JSON parse error: {e}")
        return []


# ============================================================
# 🚀 DB Verification Flow (Per-Request Client)
# ============================================================

async def verify_db_operations(db_config: dict):
    print("Inside the verify db operation")
    validations = []
    overall_status = "success"
    connection_id = None
    test_id = None

    # ✅ Create NEW MCP client per request
    async with get_mcp_client() as client:

        # --------------------------------------------------------
        # 1️⃣ CONNECT
        # --------------------------------------------------------
        try:
            db_config["ssl_mode"] = os.getenv("DB_SSL_MODE", "disable")

            conn_resp = await client.call_tool(
                "connect_db",
                db_config
            )

            conn_data = _parse_mcp_result(conn_resp)

            if not conn_data or "connection_id" not in conn_data:
                raise Exception("Database connection failed")

            connection_id = conn_data["connection_id"]

            validations.append({
                "toolName": "test_db_connection",
                "status": "success",
                "message": "Database connection established successfully."
            })

        except Exception as e:
            logger.error(f"Connection failed: {e}")

            return {
                "status": "failure",
                "statusCode": 500,
                "details": {
                    "overallStatus": "failure",
                    "validations": [{
                        "toolName": "test_db_connection",
                        "status": "failure",
                        "message": str(e)
                    }],
                },
            }

        # --------------------------------------------------------
        # 2️⃣ INSERT
        # --------------------------------------------------------
        try:
            insert_result = await client.call_tool(
                "create_row",
                {
                    "connection_id": connection_id,
                    "table": TEST_TABLE,
                    "data": {
                        "name": "connection-test",
                        "is_active": True
                    },
                    "returning": ["id"],
                },
            )

            inserted = _parse_mcp_result(insert_result)

            if not inserted:
                raise Exception("Insert operation failed")

            test_id = inserted[0]["id"]

            validations.append({
                "toolName": "insert_entry",
                "status": "success",
                "message": f"Inserted test row with ID {test_id}."
            })

        except Exception as e:
            overall_status = "failure"
            logger.error(f"Insert failed: {e}")

            validations.append({
                "toolName": "insert_entry",
                "status": "failure",
                "message": str(e)
            })

        # --------------------------------------------------------
        # 3️⃣ READ
        # --------------------------------------------------------
        if test_id:
            try:
                read_result = await client.call_tool(
                    "read_rows",
                    {
                        "connection_id": connection_id,
                        "table": TEST_TABLE,
                        "filters": {"id": test_id},
                        "limit": 1,
                    },
                )

                rows = _parse_mcp_result(read_result)

                if not rows:
                    raise Exception("Read operation failed — no row returned")

                validations.append({
                    "toolName": "get_entry",
                    "status": "success",
                    "message": f"Fetched test row ID {test_id} successfully."
                })

            except Exception as e:
                overall_status = "failure"
                logger.error(f"Read failed: {e}")

                validations.append({
                    "toolName": "get_entry",
                    "status": "failure",
                    "message": str(e)
                })

        # --------------------------------------------------------
        # 4️⃣ UPDATE
        # --------------------------------------------------------
        if test_id:
            try:
                await client.call_tool(
                    "update_rows",
                    {
                        "connection_id": connection_id,
                        "table": TEST_TABLE,
                        "data": {"is_active": False},
                        "filters": {"id": test_id},
                        "returning": ["id"],
                    },
                )

                validations.append({
                    "toolName": "update_entry",
                    "status": "success",
                    "message": f"Updated test row ID {test_id} successfully."
                })

            except Exception as e:
                overall_status = "failure"
                logger.error(f"Update failed: {e}")

                validations.append({
                    "toolName": "update_entry",
                    "status": "failure",
                    "message": str(e)
                })

        # --------------------------------------------------------
        # 5️⃣ DELETE
        # --------------------------------------------------------
        if test_id:
            try:
                await client.call_tool(
                    "delete_rows",
                    {
                        "connection_id": connection_id,
                        "table": TEST_TABLE,
                        "filters": {"id": test_id},
                    },
                )

                validations.append({
                    "toolName": "delete_entry",
                    "status": "success",
                    "message": f"Deleted test row ID {test_id} successfully."
                })

            except Exception as e:
                overall_status = "failure"
                logger.error(f"Delete failed: {e}")

                validations.append({
                    "toolName": "delete_entry",
                    "status": "failure",
                    "message": str(e)
                })

    return {
        "status": "success" if overall_status == "success" else "failure",
        "statusCode": 200 if overall_status == "success" else 500,
        "details": {
            "overallStatus": overall_status,
            "validations": validations,
        },
    }

