import graphene

from schemas.graphql.containerRegistrySchema import (
    ContainerRegistryInput,
    ContainerRegistryOutput,
)
from services.containerRegistryService import (
    call_test_registry_connectivity,
    call_test_image_pull,
    call_test_image_push,
)


class TestRegistryConnectivityMutation(graphene.Mutation):
    """
    Tests connectivity and authentication with the external container registry.
    Requires: registryServer, username, password.
    """

    class Arguments:
        input = ContainerRegistryInput(required=True)

    Output = ContainerRegistryOutput

    async def mutate(self, info, input):
        try:
            result = await call_test_registry_connectivity(
                registry_server=input.registry_server,
                username=input.username,
                password=input.password,
            )
            return ContainerRegistryOutput(
                status_code=200,
                status_message="Success",
                result=result,
            )
        except Exception as e:
            return ContainerRegistryOutput(
                status_code=500,
                status_message="Failed",
                result=str(e),
            )


class TestImagePullMutation(graphene.Mutation):
    """
    Tests read (pull) access by fetching the image manifest from the registry.
    Requires: registryServer, username, password, imageName, imageTag.
    """

    class Arguments:
        input = ContainerRegistryInput(required=True)

    Output = ContainerRegistryOutput

    async def mutate(self, info, input):
        try:
            if not input.image_name or not input.image_tag:
                return ContainerRegistryOutput(
                    status_code=400,
                    status_message="Failed",
                    result="imageName and imageTag are required for pull test.",
                )
            result = await call_test_image_pull(
                registry_server=input.registry_server,
                username=input.username,
                password=input.password,
                image_name=input.image_name,
                image_tag=input.image_tag,
            )
            return ContainerRegistryOutput(
                status_code=200,
                status_message="Success",
                result=result,
            )
        except Exception as e:
            return ContainerRegistryOutput(
                status_code=500,
                status_message="Failed",
                result=str(e),
            )


class TestImagePushMutation(graphene.Mutation):
    """
    Tests write (push) access by copying a tiny image then deleting it.
    Requires: registryServer, username, password, imageName, imageTag.
    """

    class Arguments:
        input = ContainerRegistryInput(required=True)

    Output = ContainerRegistryOutput

    async def mutate(self, info, input):
        try:
            if not input.image_name or not input.image_tag:
                return ContainerRegistryOutput(
                    status_code=400,
                    status_message="Failed",
                    result="imageName and imageTag are required for push test.",
                )
            result = await call_test_image_push(
                registry_server=input.registry_server,
                username=input.username,
                password=input.password,
                image_name=input.image_name,
                image_tag=input.image_tag,
            )
            return ContainerRegistryOutput(
                status_code=200,
                status_message="Success",
                result=result,
            )
        except Exception as e:
            return ContainerRegistryOutput(
                status_code=500,
                status_message="Failed",
                result=str(e),
            )


'''
mutation testRegistryConnectivity {
    testRegistryConnectivity(input: {
        registryServer: "<registry-server>"
        username: "<username>"
        password: "<password>"
    }) {
        statusCode
        statusMessage
        result
    }
}

mutation testImagePull {
    testImagePull(input: {
        registryServer: "<registry-server>"
        username: "<username>"
        password: "<password>"
        imageName: "<image-name>"
        imageTag: "<image-tag>"
    }) {
        statusCode
        statusMessage
        result
    }
}

mutation testImagePush {
    testImagePush(input: {
        registryServer: "<registry-server>"
        username: "<username>"
        password: "<password>"
        imageName: "<image-name>"
        imageTag: "<image-tag>"
    }) {
        statusCode
        statusMessage
        result
    }
}
'''
