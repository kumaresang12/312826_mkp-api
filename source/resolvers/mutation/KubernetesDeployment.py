import graphene
import services.kubernetesDeploymentService as service
from services.auth.agent_contribution_authorization import check_roles_with_response
from services.auth.contibution_roles import CONTRIBUTOR, ADMIN
from schemas.graphql.kubernetesDeploymentSchema import (
    KubernetesDeploymentInput,
    KubernetesDeploymentOutput,
)


class KubernetesDeployment(graphene.Mutation):
    class Arguments:
        input = KubernetesDeploymentInput(required=True)

    Output = KubernetesDeploymentOutput

    @check_roles_with_response(KubernetesDeploymentOutput, ADMIN, CONTRIBUTOR, unauthorized_kwargs={"endpoint": None, "data": None})
    async def mutate(self, info, input):
        result = await service.deploy_to_kubernetes(info, dict(input))

        return KubernetesDeploymentOutput(
            status_code=result["status_code"],
            status_message=result["status_message"],
            endpoint=result.get("endpoint"),
            data=result.get("data"),
        )


class KubernetesMutation(graphene.ObjectType):
    kubernetes_deployment = KubernetesDeployment.Field()
