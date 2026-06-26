from services.validateA2AAgentService import validate_a2a_agent_service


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

        if not agent["data"]:

            validation_results.append({
                "asset_id": asset_id,
                "validation_status": "FAILED",
                "validation_message": "Manifest or config fetch failed"
            })

            continue

        try:

            if len(agent["data"]) < 2:
                validation_results.append({
                    "asset_id": asset_id,
                    "validation_status": "FAILED",
                    "validation_message": "Manifest or config missing"
                })
                continue

            manifest = agent["data"][0]
            config = agent["data"][1]

            response = await validate_a2a_agent_service(
                a2a_config=config,
                manifest_file=manifest
            )

            print("VALIDATION RESPONSE")
            print(response)

            status_code = (
                response.get("statusCode")
                or response.get("status_code")
                or 500
            )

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
                    "validation_message": response.get(
                        "message",
                        "A2A validation failed"
                    )
                })

        except Exception as e:

            print(f"Validation Error: {str(e)}")

            validation_results.append({
                "asset_id": asset_id,
                "validation_status": "FAILED",
                "validation_message": str(e)
            })

    return validation_results