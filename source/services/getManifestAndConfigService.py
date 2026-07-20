import json
import base64
import os
from fastmcp import Client
from connector.mcp.s3_connector import S3Connector
from services.contributeService import fetch_object_storage_config

async def get_manifest_and_config(item):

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
            manifest_file = await client.call_tool(
                "read_file",
                {
                    "storage_type": config.storage_type,
                    "credentials": encoded_creds,
                    "file_path": f"contribution/agent/{contribution_id}/manifest/manifest.json",
                    "file_name": "manifest.json"
                }
            )
        except Exception:
            return {
                "status": "FAILED",
                "status_message": f"Manifest file not found for contribution_id {contribution_id}",
                "data": {}
            }

        try:
            config_file = await client.call_tool(
                "read_file",
                {
                    "storage_type": config.storage_type,
                    "credentials": encoded_creds,
                    "file_path": f"contribution/agent/{contribution_id}/config/config.json",
                    "file_name": "config.json"
                }
            )
        except Exception:
            return {
                "status": "FAILED",
                "status_message": f"Config file not found for contribution_id {contribution_id}",
                "data": {}
            }

        manifest_content = (getattr(manifest_file, "structured_content", {}) or {}).get("content")
        config_content = (getattr(config_file, "structured_content", {}) or {}).get("content")

        if not manifest_content:
            return {
                "status": "FAILED",
                "status_message": f"Manifest file not found for contribution_id {contribution_id}",
                "data": {}
            }

        if not config_content:
            return {
                "status": "FAILED",
                "status_message": f"Config file not found for contribution_id {contribution_id}",
                "data": {}
            }

        return {
            "status": "SUCCESS",
            "status_message": "Fetched manifests and configs successfully",
            "data": {
                "asset_id": item["asset_id"],
                "name": item.get("name"),
                "a2a_compliant": item["a2a_compliant"],
                "data": [
                    manifest_content,
                    config_content
                ]
            }
        }