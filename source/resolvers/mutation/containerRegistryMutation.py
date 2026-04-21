import graphene
import logging

from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.containerRegistrySchema import (
    ContainerRegistryInput,
    ContainerRegistryOutput,
)
from services.containerRegistryService import (
    call_test_registry_connectivity,
    call_test_image_pull,
    call_test_image_push,
    save_registry_config,
)

logger = logging.getLogger(__name__)


def _build_output(result: str) -> ContainerRegistryOutput:
    """
    server.py tools always prefix responses with ✅ (success) or ❌ (failure).
    Parse that prefix to set the correct status_code and status_message so the
    GraphQL caller never has to read the raw result string to detect failure.
    """
    if result.startswith("✅"):
        return ContainerRegistryOutput(
            status_code=200,
            status_message="Success",
            result=result,
        )
    return ContainerRegistryOutput(
        status_code=500,
        status_message="Failed",
        result=result,
    )


class TestRegistryConnectivityMutation(graphene.Mutation):
    """
    Tests connectivity and authentication with the external container registry.
    On success, persists the registry server name and encrypted credentials
    into neump.app_configurations (config_type = 'container registry').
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
            output = _build_output(result)

            # ── Persist config only when connectivity test passed ──────────
            if output.status_code == 200:
                try:
                    db_pool = await get_db_pool()
                    if isinstance(db_pool, DBConnectionError):
                        logger.warning(
                            "DB unavailable; skipping registry config save: %s",
                            db_pool.error,
                        )
                    else:
                        # Store the encrypted credentials received from the UI.
                        # config_type  = 'container registry'
                        # config_name  = registry_server
                        # config_data  = {"registry_username": <enc>, "registry_password": <enc>}
                        await save_registry_config(
                            db_pool=db_pool,
                            registry_server=input.registry_server,
                            encrypted_username=input.username,
                            encrypted_password=input.password,
                        )
                except Exception as db_err:
                    # DB save failure must NOT fail the connectivity result
                    # returned to the caller.
                    logger.error("Failed to save registry config to DB: %s", db_err)

            return output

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
            return _build_output(result)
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
            return _build_output(result)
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
from services.encryption.encryptionData import decrypt_key


def _decrypt_credentials(username: str, password: str):
    """
    Decrypts the encrypted username and password received from the React UI.
    Returns (decrypted_username, decrypted_password, error_output).
    error_output is None on success, or a ContainerRegistryOutput on failure.
    """
    decrypted_username, ok = decrypt_key(username)
    if not ok:
        return None, None, ContainerRegistryOutput(
            status_code=400,
            status_message="Failed",
            result=f"Failed to decrypt username: {decrypted_username}",
        )

    decrypted_password, ok = decrypt_key(password)
    if not ok:
        return None, None, ContainerRegistryOutput(
            status_code=400,
            status_message="Failed",
            result=f"Failed to decrypt password: {decrypted_password}",
        )

    return decrypted_username, decrypted_password, None


class TestRegistryConnectivityMutation(graphene.Mutation):
    """
    Tests connectivity and authentication with the external container registry.
    Requires: registryServer, username (encrypted), password (encrypted).
    """

    class Arguments:
        input = ContainerRegistryInput(required=True)

    Output = ContainerRegistryOutput

    async def mutate(self, info, input):
        try:
            username, password, err = _decrypt_credentials(input.username, input.password)
            if err:
                return err

            result = await call_test_registry_connectivity(
                registry_server=input.registry_server,
                username=username,
                password=password,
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
    Requires: registryServer, username (encrypted), password (encrypted), imageName, imageTag.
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

            username, password, err = _decrypt_credentials(input.username, input.password)
            if err:
                return err

            result = await call_test_image_pull(
                registry_server=input.registry_server,
                username=username,
                password=password,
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
    Requires: registryServer, username (encrypted), password (encrypted), imageName, imageTag.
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

            username, password, err = _decrypt_credentials(input.username, input.password)
            if err:
                return err

            result = await call_test_image_push(
                registry_server=input.registry_server,
                username=username,
                password=password,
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
        username: "<encrypted-username>"
        password: "<encrypted-password>"
    }) {
        statusCode
        statusMessage
        result
    }
}

mutation testImagePull {
    testImagePull(input: {
        registryServer: "<registry-server>"
        username: "<encrypted-username>"
        password: "<encrypted-password>"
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
        username: "<encrypted-username>"
        password: "<encrypted-password>"
        imageName: "<image-name>"
        imageTag: "<image-tag>"
    }) {
        statusCode
        statusMessage
        result
    }
}
'''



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
            return _build_output(result)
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
            return _build_output(result)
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
