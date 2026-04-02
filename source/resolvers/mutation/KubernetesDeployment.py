import graphene
import services.kubernetesDeploymentService as service
from schemas.graphql.kubernetesDeploymentSchema import (
    KubernetesDeploymentInput,
    KubernetesDeploymentOutput,
)


class KubernetesDeployment(graphene.Mutation):
    class Arguments:
        input = KubernetesDeploymentInput(required=True)

    Output = KubernetesDeploymentOutput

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
