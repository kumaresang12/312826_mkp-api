from streamlit import json

from connector.database.postgresConnector import get_db_pool, DBConnectionError
from services.AgentCoreService import invoke_agentCore_runtime 
from schemas.graphql.invokeAgentRuntimeSchema import InvokeAgentRuntimeOutputSchema, InvokeAgentRuntimeDataUnion, MessageObject, AgentRuntimeOutputDetails  

async def runtime_invocation_handler(asset_id,agent_runtime_type,username,user_prompt,session_id): 
    # Fetch the agent runtime ARN for the given asset_id from the database
    # CREATE TABLE neump.agent_registry (
	# asset_id VARCHAR PRIMARY KEY,
	# AWS_Bedrock_AgentCore JSONB,
    #  Google_Vertex_AI JSONB,
    #  Azure_ChatGPT JSONB,
    #  custom_agent_details JSONB
    # )

    try:
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))
        async with db_pool.acquire() as conn:
            result = await conn.fetchrow(
                """
                SELECT AWS_Bedrock_AgentCore, Google_Vertex_AI, Azure_ChatGPT, custom_agent_details
                FROM neump.runtime_registry
                WHERE asset_id = $1
                """,
                asset_id
            )

            if not result:
                raise Exception(f"No agent runtime found for asset_id: {asset_id}")
            

            agent_runtime_arn = result['AWS_Bedrock_AgentCore']['arn'] if result['AWS_Bedrock_AgentCore'] else None
            region = result['AWS_Bedrock_AgentCore']['region'] if result['AWS_Bedrock_AgentCore'] else None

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
