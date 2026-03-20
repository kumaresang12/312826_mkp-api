from streamlit import json

from connector.database.postgresConnector import get_db_pool, DBConnectionError
from services.AgentCoreService import invoke_agentCore_runtime 
from schemas.graphql.invokeAgentRuntimeSchema import InvokeAgentRuntimeOutputSchema, InvokeAgentRuntimeDataUnion, MessageObject, AgentRuntimeOutputDetails  

async def runtime_invocation_handler(agent_id,agent_runtime_type,username,user_prompt,session_id): 
    # Fetch the agent runtime ARN for the given agent_id from the database
    try:
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))
        async with db_pool.acquire() as conn:
            result = await conn.fetchrow(
                """
                SELECT agent_runtime_arn, region
                FROM neump.runtime_registry
                WHERE agent_id = $1
                """,
                agent_id
            )

            if not result:
                raise Exception(f"No agent runtime found for agent_id: {agent_id}")
                
            agent_runtime_arn = result['agent_runtime_arn']
            region = result['region']

        input_data = json.dumps({"prompt": user_prompt})
        runtime_session_id = session_id  # Use the provided session ID
        if agent_runtime_type == 'AWS_Bedrock_AgentCore':
            response = invoke_agentCore_runtime(
                agent_runtime_arn=agent_runtime_arn,
                input_data=input_data,
                region=region,
                runtime_session_id=runtime_session_id,
                qualifier="DEFAULT"
            )
            
            print(f"AgentCore response: {response}")
            agentCore_response = response["response"].read()
            
        if agent_runtime_type == 'Google_Vertex_AI':
            # Call the Google Vertex AI invocation function here
            pass
        
        if agent_runtime_type == 'Azure_ChatGPT':
            # Call the Azure ChatGPT invocation function here
            pass

        if agent_runtime_type == 'Custom':
            # Call the Custom agent invocation function here
            pass

        return InvokeAgentRuntimeOutputSchema(
            status_code=200,
            status_message="Invocation successful",
            data=InvokeAgentRuntimeDataUnion(
                output_details=AgentRuntimeOutputDetails(output=agentCore_response)
            )
        )
    except Exception as e:
        print(f"ERROR while invoking agent runtime: {str(e)}")
        return InvokeAgentRuntimeOutputSchema(
            status_code=500,
            status_message="Invocation failed",
            data=InvokeAgentRuntimeDataUnion(
                message_object=MessageObject(message=str(e))
            )
        )
