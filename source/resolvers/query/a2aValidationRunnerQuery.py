import graphene

from services.agentDetailsService import get_active_agents
from services.getManifestAndConfigService import get_manifest_and_config
from services.a2aValidationRunnerService import trigger_a2a_validation

from connector.database.postgresConnector import get_db_pool
from schemas.graphql.a2aValidationRunnerOutputSchema import AgentDetails


class AgentQuery(graphene.ObjectType):
    get_agents = graphene.Field(AgentDetails)

    async def resolve_get_agents(self, info):

        try:

            print(" STARTING FLOW ")

            pool = await get_db_pool()
            print("DB Pool Created")

            service1_output = await get_active_agents(pool)
            print(" SERVICE 1 OUTPUT ")
            print(service1_output)

            if not service1_output:
                return AgentDetails(
                    status="FAILED",
                    status_message="Service 1 returned no agents",
                    data={}
                )

            service2_output = await get_manifest_and_config(
                service1_output
            )

            print(" SERVICE 2 OUTPUT ")
            print(service2_output)

            if service2_output["status"] != "SUCCESS":
                return AgentDetails(
                    status="FAILED",
                    status_message=service2_output["status_message"],
                    data={
                        "service1": service1_output,
                        "service2": service2_output
                    }
                )

            

            service3_output = await trigger_a2a_validation(
                service2_output["data"]
            )

            print(" SERVICE 3 OUTPUT ")
            print(service3_output)

            print(" FLOW COMPLETED SUCCESSFULLY ")

            return AgentDetails(
                status="SUCCESS",
                status_message="Flow executed successfully",
                data={
                    "service1": service1_output,
                    "service2": service2_output,
                    "service3": service3_output
                }
            )

        except Exception as e:

            print("FLOW FAILED ")
            print(str(e))

            return AgentDetails(
                status="FAILED",
                status_message=str(e),
                data={}
            )