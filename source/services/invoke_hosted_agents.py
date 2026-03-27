import json

from httpx import AsyncClient

async def invoke_hosted_agent(agent_endpoint, extra_variables):
    print("Extra variables: ", extra_variables)
    payload = extra_variables or {}

    if isinstance(payload, str):
        payload = json.loads(payload)

    if not isinstance(payload, dict):
        raise ValueError("extra_variables must be a JSON object for hosted agents")

    print("Payload: ", payload)

    async with AsyncClient() as client:
        headers = {"Content-Type": "application/json"}
        response = await client.post(agent_endpoint, json=payload, headers=headers)
        print("Response: ", response)
        response.raise_for_status()

        try:
            print("Response JSON: ", response.json())
            return response.json()
        except json.JSONDecodeError:
            print("Response Text: ", response.text)
            return {"response": response.text}

