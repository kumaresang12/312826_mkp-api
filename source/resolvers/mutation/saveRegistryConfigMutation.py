import graphene
from schemas.graphql.registryConfigSchema import (
    RegistryConfigInput,
    RegistryConfigOutput,
    FetchRegistryConfigOutput,
    RegistryConfigModel,
)
from services.registryConfigService import save_registry_config, fetch_registry_config


class SaveRegistryConfigMutation(graphene.Mutation):
    """
    Saves (or updates) container registry server credentials in neump.registry_config.
    Password is base64-encoded at rest.
    Run this mutation to persist credentials before calling testRegistryConnectivity.
    """

    class Arguments:
        input = RegistryConfigInput(required=True)

    Output = RegistryConfigOutput

    async def mutate(self, info, input):
        try:
            result = await save_registry_config(
                registry_server=input.registry_server,
                registry_type=input.registry_type,
                username=input.username,
                password=input.password,
            )
            if result["success"]:
                return RegistryConfigOutput(
                    status_code=200,
                    status_message="Success",
                    data="Registry configuration saved successfully.",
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
