from services.validateA2 import validate_a2a_agent_service


async def trigger_a2a_validation(agent_data):

    validation_results = []

    for agent in agent_data:

        asset_id = agent["asset_id"]
        a2a_compliant = agent["a2a_compliant"]

        if not a2a_compliant:

            validation_results.append({
                "asset_id": asset_id,
                "validation_status": "SKIPPED",
                "validation_message": "A2A compliant is false"
            })

            continue

        try:

            manifest, config = agent["data"]

            response = await validate_a2a_agent_service(
                a2a_config=config,
                manifest_file=manifest
            )

            status_code = response.get("status_code", 500)

            if status_code == 200:

                validation_results.append({
                    "asset_id": asset_id,
                    "validation_status": "SUCCESS",
                    "validation_message": "A2A validation completed successfully"
                })

            else:

                validation_results.append({
                    "asset_id": asset_id,
                    "validation_status": "FAILED",
                    "validation_message": "A2A validation failed"
                })

        except Exception:

            validation_results.append({
                "asset_id": asset_id,
                "validation_status": "FAILED",
                "validation_message": "Error occurred during validation"
            })

    return validation_results