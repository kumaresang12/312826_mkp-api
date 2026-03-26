import boto3
import json
import config.config as config

def deploy_agent_to_runtime(agent_runtime_name, image_uri, role_arn, region, idle_timeout=300, max_lifetime=1800, environment_variables={},):
    client = boto3.client('bedrock-agentcore-control', region_name=region)
    response = client.create_agent_runtime(
        agentRuntimeName=agent_runtime_name,
        agentRuntimeArtifact={
            'containerConfiguration': {
                'containerUri': image_uri
            }
        },
        networkConfiguration={"networkMode": "PUBLIC"},
        roleArn=role_arn,
        lifecycleConfiguration={
            'idleRuntimeSessionTimeout': idle_timeout,  # 5 min, configurable
            'maxLifetime': max_lifetime                # 30 minutes, configurable
        },
        environmentVariables=environment_variables
    )

    print(f"Agent Runtime created successfully!")
    print(f"Agent Runtime ARN: {response['agentRuntimeArn']}")
    print(f"Status: {response['status']}")

def invoke_agentCore_runtime(agent_runtime_arn, input_data, region, runtime_session_id, qualifier):
    print("invoke_agentCore_runtime function")
    client = boto3.client('bedrock-agentcore', region_name=region, aws_access_key_id=config.AWS_ACCESS_KEY_ID, aws_secret_access_key=config.AWS_SECRET_ACCESS_KEY)
    payload = json.dumps({"prompt": input_data})
    response = client.invoke_agent_runtime(
        agentRuntimeArn=agent_runtime_arn,
        runtimeSessionId=runtime_session_id,
        payload=payload,
    )

    print("response details : ", response)


    response_body = response["response"].read().decode("utf-8")
    print(type(response_body))
    print(type(response["response"].read()))
    response_data = json.loads(response_body)
    print("Agent Response:", response_data)
    return response_data
