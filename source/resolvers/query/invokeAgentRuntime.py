import json
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from services.AgentCoreService import invoke_agentCore_runtime 
from schemas.graphql.invokeAgentRuntimeSchema import InvokeAgentRuntimeOutputSchema


async def runtime_invocation_handler(root,info,asset_id,agent_runtime_type,username,user_prompt,session_id): 
    try:
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))
        async with db_pool.acquire() as conn:
            result = await conn.fetchrow(
                """
                SELECT aws_bedrock_agentcore, google_vertex_ai, azure_chatgpt, custom_agent_details
                FROM neump.runtime_registry
                WHERE asset_id = $1
                """,
                asset_id
            )

            if not result:
                raise Exception(f"No agent runtime found for asset_id: {asset_id}")
            print("runtime registry agent table details : ",result)

            aws_data = result.get('aws_bedrock_agentcore')
            if isinstance(aws_data, str):
                aws_data = json.loads(aws_data)

            agent_runtime_arn = aws_data.get('arn')
            region = aws_data.get('region')


            #result = json.loads(result['aws_bedrock_agentcore'])
            #agent_runtime_arn = result['arn'] if result else None
            #region = result['region'] if result else None

        print(agent_runtime_arn)
        input_data = json.dumps({"prompt": user_prompt})
        runtime_session_id = session_id  # Use the provided session ID
        if agent_runtime_type == 'AWS_Bedrock_AgentCore':
            print("inside the AWS bed Rock agentcore function")
            response = invoke_agentCore_runtime(
                agent_runtime_arn=agent_runtime_arn,
                input_data=input_data,
                region=region,
                runtime_session_id=runtime_session_id,
                qualifier="DEFAULT"
            )
            
            print("AgentCore response : ",response)
            #agentCore_response = response["response"].read().decode("utf-8")
            agentCore_response = response["response"]
            print(agentCore_response)
            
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
            data=agentCore_response
        )
    except Exception as e:
        print(f"ERROR while invoking agent runtime: {str(e)}")
        return InvokeAgentRuntimeOutputSchema(
            status_code=500,
            status_message="Invocation failed",
            data="Failed to invoke agent runtime."
        )
