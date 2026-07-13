from graphene import ObjectType, String, Int, InputObjectType


class KubernetesDeploymentInput(InputObjectType):
    repo_url = String(required=True)          
    branch = String(required=True)            
    namespace = String(required=True)         
    agent_name = String(required=True)
    auth_type = String(required=True)
    route = String(required=True)

class KubernetesDeploymentOutput(ObjectType):
    status_code = Int()
    status_message = String()
    endpoint = String()
    data = String()