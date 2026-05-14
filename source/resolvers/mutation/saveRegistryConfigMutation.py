import graphene
from schemas.graphql.registryConfigSchema import (
    RegistryConfigInput,
    RegistryConfigOutput,
    FetchRegistryConfigOutput,
    RegistryConfigModel,
)
from services.registryConfigService import (
    save_registry_config,
    fetch_registry_config,
    validate_and_save_registry_config,
)
from services.encryption.encryptionData import decrypt_key


class SaveRegistryConfigMutation(graphene.Mutation):
    """
    Validates registry credentials via the registry-tester MCP server, then saves
    (or updates) the credentials in neump.app_configurations and AWS Secrets Manager.

    image_name and image_tag are optional.  When supplied, pull and push access are
    also verified before the credentials are persisted.
    """

    class Arguments:
        input = RegistryConfigInput(required=True)
        image_name = graphene.String(required=False, default_value="")
        image_tag = graphene.String(required=False, default_value="latest")

    Output = RegistryConfigOutput

    async def mutate(self, info, input, image_name="", image_tag="latest"):
        try:
            # The client sends AES-GCM encrypted credentials (via encryptionData.py).
            # Decrypt them here so plaintext is used for registry validation and
            # AWS Secrets Manager storage (the MCP server applies KMS on its end).
            plain_username, ok = decrypt_key(input.username)
            if not ok:
                return RegistryConfigOutput(
                    status_code=400,
                    status_message="Bad Request",
                    data=f"Failed to decrypt username: {plain_username}",
                )

            plain_password, ok = decrypt_key(input.password)
            if not ok:
                return RegistryConfigOutput(
                    status_code=400,
                    status_message="Bad Request",
                    data=f"Failed to decrypt password: {plain_password}",
                )

            result = await validate_and_save_registry_config(
                registry_server=input.registry_server,
                registry_type=input.registry_type,
                username=plain_username,
                password=plain_password,
                image_name=image_name,
                image_tag=image_tag,
            )

            validation = result["validation"]
            if not validation["success"]:
                failed_step = next(
                    (s for s in validation["steps"] if not s["passed"]), {}
                )
                return RegistryConfigOutput(
                    status_code=422,
                    status_message="Validation Failed",
                    data=(
                        f"Registry validation failed at step '{failed_step.get('name', 'unknown')}': "
                        f"{failed_step.get('message', '')}"
                    ),
                )

            save_result = result.get("save_result", {})
            if save_result and save_result.get("success"):
                secret_msg = save_result.get("secret_manager_message", "")
                # A successful AWS store returns a message starting with "Stored".
                # A gracefully skipped store (AWS_KMS_KEY_ID not configured) returns
                # a message starting with "Skipped" and is also treated as OK.
                # Any other message means the store genuinely failed → 207.
                aws_ok = not secret_msg or secret_msg.startswith("Stored") or secret_msg.startswith("Skipped")
                if not aws_ok:
                    return RegistryConfigOutput(
                        status_code=207,
                        status_message="Partial Success",
                        data=(
                            "Registry configuration saved to database successfully, "
                            f"but AWS Secrets Manager store failed: {secret_msg}"
                        ),
                    )
                data_msg = "Registry configuration validated and saved successfully."
                if secret_msg:
                    data_msg += f" AWS Secrets Manager: {secret_msg}"
                return RegistryConfigOutput(
                    status_code=200,
                    status_message="Success",
                    data=data_msg,
                )

            return RegistryConfigOutput(
                status_code=500,
                status_message="Failed",
                data="Insert/update did not complete as expected.",
            )
        except Exception as e:
            return RegistryConfigOutput(
                status_code=500,
                status_message="Failed",
                data=str(e),
            )


async def fetch_registry_config_resolver(root, info):
    """Query resolver — returns all stored registry configs (password excluded)."""
    try:
        rows = await fetch_registry_config()
        return FetchRegistryConfigOutput(
            status_code=200,
            status_message="Success",
            data=[
                RegistryConfigModel(
                    id=r["id"],
                    registry_server=r["registry_server"],
                    registry_type=r["registry_type"],
                    username=r["username"],
                )
                for r in rows
            ],
        )
    except Exception as e:
        return FetchRegistryConfigOutput(
            status_code=500,
            status_message="Failed",
            data=[],
        )


'''
# ── Save / upsert registry credentials ───────────────────────────────────────
mutation saveRegistryConfig {
    saveRegistryConfig(input: {
        registryServer: "<registry-server>"
        registryType: "gitlab"
        username: "<username>"
        password: "<password>"
    }) {
        statusCode
        statusMessage
        data
    }
}

# ── Verify data was stored (password is never returned) ──────────────────────
query fetchRegistryConfig {
    fetchRegistryConfig {
        statusCode
        statusMessage
        data {
            id
            registryServer
            registryType
            username
        }
    }
}
'''

