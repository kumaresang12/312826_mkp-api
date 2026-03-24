from httpx import AsyncClient

async def invoke_hosted_agent(agent_endpoint):
    async with AsyncClient() as client:
        payload = {}
        response = await client.post(agent_endpoint, data=payload)
        return response.json()
