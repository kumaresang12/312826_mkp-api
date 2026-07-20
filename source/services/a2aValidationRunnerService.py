from services.validateA2AAgentService import validate_a2a_agent_service


async def trigger_a2a_validation(agent):

    asset_id = agent["asset_id"]

    if not agent.get("data") or len(agent["data"]) < 2:
        return {
            "asset_id": asset_id,
            "validation_status": "FAILED",
            "validation_message": "Manifest or config data is missing"
        }

    try:

        manifest = agent["data"][0]
        config = agent["data"][1]

        if not manifest:
            return {
                "asset_id": asset_id,
                "validation_status": "FAILED",
                "validation_message": "Manifest data is missing"
            }

        if not config:
            return {
                "asset_id": asset_id,
                "validation_status": "FAILED",
                "validation_message": "Config data is missing"
            }

        response = await validate_a2a_agent_service(
            a2a_config=config,
            manifest_file=manifest
        )

        if not response:
            return {
                "asset_id": asset_id,
                "validation_status": "FAILED",
                "validation_message": "A2A validation returned empty response"
            }

        status_code = (
            response.get("statusCode")
            or response.get("status_code")
            or 500
        )

        if status_code == 200:
            return {
                "asset_id": asset_id,
                "validation_status": "SUCCESS",
                "validation_message": "A2A validation completed successfully"
            }

        return {
            "asset_id": asset_id,
            "validation_status": "FAILED",
            "validation_message": response.get(
                "message",
                "A2A validation failed"
            )
        }

    except Exception as e:

        return {
            "asset_id": asset_id,
            "validation_status": "FAILED",
            "validation_message": str(e)
        }