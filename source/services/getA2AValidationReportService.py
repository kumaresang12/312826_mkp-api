import json
import base64
import os

from fastmcp import Client

from connector.mcp.s3_connector import S3Connector
from services.contributeService import fetch_object_storage_config


async def get_a2a_validation_report(item):

    configs = await fetch_object_storage_config()

    if not configs:
        return {
            "status": "FAILED",
            "status_message": "No active storage config found",
            "data": {}
        }

    config = configs[0]

    encoded_creds = base64.b64encode(
        json.dumps({
            "access_key": config.access_key,
            "secret_key": config.secret_key,
            "bucket_name": config.bucket_name,
            "region": config.region
        }).encode()
    ).decode()

    async with Client(os.getenv("STORAGE_MCP_URL")) as client:

        connection = await S3Connector(
            client,
            config.storage_type,
            encoded_creds
        ).check_connection()

        if connection["status_code"] != 200:
            return {
                "status": "FAILED",
                "status_message": connection["message"],
                "data": {}
            }

        contribution_id = item["contribution_id"]

        try:
            report_file = await client.call_tool(
                "read_file",
                {
                    "storage_type": config.storage_type,
                    "credentials": encoded_creds,
                    "file_path": (
                        f"contribution/agent/"
                        f"{contribution_id}/report/"
                        f"a2a_validation_report.json"
                    ),
                    "file_name": "a2a_validation_report.json"
                }
            )

        except Exception:
            return {
                "status": "FAILED",
                "status_message": (
                    f"Validation report not found "
                    f"for contribution_id {contribution_id}"
                ),
                "data": {}
            }

        report_content = (
            getattr(report_file, "structured_content", {}) or {}
        ).get("content")

        if not report_content:
            return {
                "status": "FAILED",
                "status_message": (
                    f"Validation report content not found "
                    f"for contribution_id {contribution_id}"
                ),
                "data": {}
            }

        return {
            "status": "SUCCESS",
            "status_message": "Validation report fetched successfully",
            "data": report_content
        }