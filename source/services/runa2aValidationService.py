from connector.database.postgresConnector import get_db_pool

from services.agentDetailsService import get_active_agents
from services.getManifestAndConfigService import get_manifest_and_config
from services.a2aValidationRunnerService import trigger_a2a_validation


async def run_validation():

    pool = await get_db_pool()

    service1_output = await get_active_agents(pool)

    service2_output = await get_manifest_and_config(
        service1_output
    )

    service3_output = await trigger_a2a_validation(
        service2_output["data"]
    )

    return service3_output