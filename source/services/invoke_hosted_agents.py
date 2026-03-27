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

        try:
            response_data = response.json()
        except json.JSONDecodeError:
            response_data = {"response": response.text}

        print("Response data: ", response_data)

        if response.status_code >= 400:
            raise Exception(f"Hosted agent returned {response.status_code}: {json.dumps(response_data)}")

        return response_data

