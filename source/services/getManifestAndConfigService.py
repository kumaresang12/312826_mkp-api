import json
import base64
import os
from fastmcp import Client
from connector.mcp.s3_connector import S3Connector
from services.contributeService import fetch_object_storage_config

async def get_manifest_and_config(item=None, contribution_id=None):

    # Support both legacy dict-based call and direct contribution_id call
    if contribution_id is None and item is not None:
        contribution_id = item.get("contribution_id") if isinstance(item, dict) else getattr(item, "contribution_id", None)

    if not contribution_id:
        return {
            "status": "FAILED",
            "status_message": "contribution_id is required",
            "data": {}
        }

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

        # Config file is optional — do not fail if not present
        config_content = None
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
            config_content = (getattr(config_file, "structured_content", {}) or {}).get("content")
        except Exception:
            pass

        manifest_content = (getattr(manifest_file, "structured_content", {}) or {}).get("content")

        if not manifest_content:
            return {
                "status": "FAILED",
                "status_message": f"Manifest file not found for contribution_id {contribution_id}",
                "data": {}
            }

        result_data: dict = {"manifest": manifest_content}
        if config_content is not None:
            result_data["config"] = config_content

        # Preserve legacy shape when called with an item dict
        if item is not None and isinstance(item, dict):
            result_data = {
                "asset_id": item.get("asset_id"),
                "name": item.get("name"),
                "a2a_compliant": item.get("a2a_compliant"),
                "data": [manifest_content] + ([config_content] if config_content is not None else []),
            }

        return {
            "status": "SUCCESS",
            "status_message": "Fetched manifests and configs successfully",
            "data": result_data
        }