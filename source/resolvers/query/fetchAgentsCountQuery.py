from schemas.graphql.fetchMetricsSchemas import FetchMetricsOutput
from services.k8sMetricsService import get_tenant_metrics
from resolvers.query.fetchAgentsQuery import fetch_agents_query

async def fetch_agents_count_query(root, info, namespace, deployment_type):
    try:
        metrics_data = {}
        agents_result = await fetch_agents_query(None, None)
        print(f"agents_result: {agents_result}")
        print(f"agents_result.data: {agents_result.data if agents_result else 'None'}")

        agent_count = 0
        if agents_result and agents_result.data:
            agent_count = len(agents_result.data)

        print(f"agent_count: {agent_count}")
        metrics_data["agents_count"] = agent_count
        metrics = await get_tenant_metrics(namespace, deployment_type)
        metrics_data["db_storage"] = metrics.get("db_storage", 0)
        metrics_data["resource_metrics"] = metrics.get("resource_metrics", {})
        print(metrics_data,"metrics data in fetch_agents_count_query")

        return FetchMetricsOutput(
            status_code=200,
            status_message="Success",
            data=metrics_data
        )

    except Exception as e:
        print(f"ERROR while Fetching Tenants Data: {str(e)}")

        return FetchMetricsOutput(
            status_code=500,
            status_message="Failed",
            data={}
        )