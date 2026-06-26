import json
import base64
import os

from fastmcp import Client
from connector.mcp.s3_connector import S3Connector
from services.contributeService import fetch_object_storage_config


async def get_manifest_and_config(data):

    TARGET_ASSETS = {
        "agent_99",
        "agent_100",
        "agent_101",
        "agent_102",
        "agent_103"
    }

    configs = await fetch_object_storage_config()

    print(" STORAGE CONFIGS ")
    print(configs)

    if not configs:
        return {
            "status": "FAILED",
            "status_message": "No active storage config found",
            "data": []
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

    results = []

    async with Client(os.getenv("STORAGE_MCP_URL")) as client:

        connection = await S3Connector(
            client,
            config.storage_type,
            encoded_creds
        ).check_connection()

        print(" CONNECTION RESULT ")
        print(connection)

        if connection["status_code"] != 200:
            return {
                "status": "FAILED",
                "status_message": connection["message"],
                "data": []
            }

        for item in data:

            print("===== PROCESSING AGENT =====")
            print(item)

            if item["asset_id"] not in TARGET_ASSETS:
                print(f"Skipping {item['asset_id']}")
                continue

            try:

                contribution_id = item["contribution_id"]

                print(f"Fetching manifest/config for {contribution_id}")

                manifest_file = await client.call_tool(
                    "read_file",
                    {
                        "storage_type": config.storage_type,
                        "credentials": encoded_creds,
                        "file_path": f"contribution/agent/{contribution_id}/manifest/manifest.json",
                        "file_name": "manifest.json"
                    }
                )

                config_file = await client.call_tool(
                    "read_file",
                    {
                        "storage_type": config.storage_type,
                        "credentials": encoded_creds,
                        "file_path": f"contribution/agent/{contribution_id}/config/config.json",
                        "file_name": "config.json"
                    }
                )

                manifest_content = (
                    getattr(manifest_file, "structured_content", {}) or {}
                ).get("content")

                config_content = (
                    getattr(config_file, "structured_content", {}) or {}
                ).get("content")

                results.append({
                    "asset_id": item["asset_id"],
                    "a2a_compliant": item["a2a_compliant"],
                    "data": [
                        manifest_content,
                        config_content
                    ]
                })

                print(f"Successfully fetched {item['asset_id']}")

            except Exception as e:

                print(f"Failed for {item['asset_id']}")
                print(str(e))

                results.append({
                    "asset_id": item["asset_id"],
                    "a2a_compliant": item["a2a_compliant"],
                    "data": [],
                    "fetch_status": "FAILED",
                    "fetch_message": str(e)
                })

    print(" SERVICE 2 OUTPUT ")
    print(results)

    return {
        "status": "SUCCESS",
        "status_message": "Fetched manifests and configs successfully",
        "data": results
    }