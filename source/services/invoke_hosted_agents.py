from httpx import AsyncClient

async def invoke_hosted_agent(agent_endpoint):
    async with AsyncClient() as client:
        headers = {"Content-Type": "application/json"}
        response = await client.post(agent_endpoint, content=b"", headers=headers)
        return response.json()
