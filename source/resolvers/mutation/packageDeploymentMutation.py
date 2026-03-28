import graphene

from schemas.graphql.packageDeploymentSchema import (
    PackageDeploymentInput,
    PackageDeploymentOutput,
)
from services.PackageDeployment import deploy_package


class PackageDeployment(graphene.Mutation):
    class Arguments:
        input = PackageDeploymentInput(required=True)

    Output = PackageDeploymentOutput

    async def mutate(self, info, input):
        return await deploy_package(info, input)


'''
mutation packageDeployment {
    packageDeployment(
        input: {
            repoUrl: "<repo_url>"
            branch: "<branch>"
            namespace: "<namespace>"
            agentName: "<agent_name>"
            authType: "<auth_type>"
        }
    ) {
        statusCode
        statusMessage
        data
    }
}
'''