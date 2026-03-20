import boto3
import json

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

def invoke_agentCore_runtime(agent_runtime_arn, input_data, region, runtime_session_id=None, qualifier="DEFAULT"):
    client = boto3.client('bedrock-agentcore', region_name=region)
    payload = json.dumps(input_data)

    input_parameters = {'agentRuntimeArn': agent_runtime_arn, "payload": payload, 'qualifier': qualifier}

    if runtime_session_id:
        input_parameters['runtimeSessionId'] = runtime_session_id

    response = client.invoke_agent_runtime(**input_parameters)
    streaming_body = response['response']
    raw_bytes = streaming_body.read()
    text_data = raw_bytes.decode('utf-8')
    json_data = json.loads(text_data)
    print(json_data)
    print(f"Invocation successful!")
    print(f"Output: {response}")

    return response