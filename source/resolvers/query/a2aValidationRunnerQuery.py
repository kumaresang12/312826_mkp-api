import graphene
from services.getActiveAgentsService import get_active_agents
from services.getManifestAndConfigService import get_manifest_and_config
from services.a2aValidationRunnerService import trigger_a2a_validation
from connector.database.postgresConnector import get_db_pool
from schemas.graphql.a2aValidationRunnerOutputSchema import AgentDetails
from schemas.graphql.a2aValidationRunnerInputSchema import AgentInput


class AgentQuery(graphene.ObjectType):

    get_active_agents = graphene.Field(
        AgentDetails,
        agent=AgentInput()
    )

    async def resolve_get_active_agents(self, info, agent=None):

        try:

            print("STEP 1 - Resolver Started")

            pool = await get_db_pool()

            active_agents = await get_active_agents(
                pool,
                agent.asset_id if agent else None,
                agent.name if agent else None
            )

            print("STEP 2 - Active Agents Fetched")
            print("ACTIVE AGENTS =", active_agents)

            if not active_agents:
                return AgentDetails(
                    status="FAILED",
                    status_message="No matching A2A agents found",
                    data={}
                )

            active_agent = active_agents[0]

            print("STEP 3 - Selected Agent")

            manifests_and_configs = await get_manifest_and_config(
                active_agent
            )

            print("STEP 4 - Manifest Fetch Completed")
            print("MANIFEST RESPONSE =", manifests_and_configs)

            if manifests_and_configs["status"] != "SUCCESS":
                return AgentDetails(
                    status="FAILED",
                    status_message=manifests_and_configs["status_message"],
                    data={}
                )

            print("STEP 5 - Before Validation")

            validation_results = await trigger_a2a_validation(
                manifests_and_configs["data"]
            )

            print("STEP 6 - Validation Completed")
            print("VALIDATION RESULT =", validation_results)

            if validation_results["validation_status"] != "SUCCESS":
                return AgentDetails(
                    status="FAILED",
                    status_message=validation_results["validation_message"],
                    data={
                        "agent": active_agent,
                        "manifests_and_configs": manifests_and_configs,
                        "validation_results": validation_results
                    }
                )

            return AgentDetails(
                status="SUCCESS",
                status_message="A2A validation completed successfully",
                data={
                    "agent": active_agent,
                    "manifests_and_configs": manifests_and_configs,
                    "validation_results": validation_results
                }
            )

        except Exception as e:

            print("STEP ERROR =", str(e))

            return AgentDetails(
                status="FAILED",
                status_message=str(e),
                data={}
            )