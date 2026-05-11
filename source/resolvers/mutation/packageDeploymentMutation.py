import graphene
from services.auth.agent_contribution_authorization import check_roles_with_response
from services.auth.contibution_roles import CONTRIBUTOR, ADMIN

from schemas.graphql.packageDeploymentSchema import (
    PackageDeploymentInput,
    PackageDeploymentOutput,
)
from services.PackageDeployment import deploy_package


class PackageDeployment(graphene.Mutation):
    class Arguments:
        input = PackageDeploymentInput(required=True)

    Output = PackageDeploymentOutput

    @check_roles_with_response(PackageDeploymentOutput, ADMIN, CONTRIBUTOR, unauthorized_kwargs={"data": None})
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