from graphene import ObjectType, String, Int, InputObjectType


class PackageDeploymentInput(InputObjectType):
    repo_url = String(required=True)          
    branch = String(required=True)            
    namespace = String(required=True)
    agent_name = String(required=True)
    auth_type = String(required=True)   


class PackageDeploymentOutput(ObjectType):
    status_code = Int()
    status_message = String()
    data = String()
