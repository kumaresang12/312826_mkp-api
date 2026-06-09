# from kubernetes import client, config

# # Load config once (optimize later if needed)
# config.load_kube_config()
# metrics_api = client.CustomObjectsApi()


# async def get_pod_metrics(namespace: str):
#     try:
#         response = metrics_api.list_namespaced_custom_object(
#             group="metrics.k8s.io",
#             version="v1beta1",
#             namespace=namespace,
#             plural="pods"
#         )

#         pod_metrics = []

#         for pod in response.get("items", []):
#             pod_name = pod["metadata"]["name"]

#             cpu = 0
#             memory = 0

#             for container in pod.get("containers", []):
#                 cpu += int(container["usage"]["cpu"].replace("n", ""))
#                 memory += int(container["usage"]["memory"].replace("Ki", ""))

#             pod_metrics.append({
#                 "pod_name": pod_name,
#                 "cpu": cpu,
#                 "memory": memory
#             })

#         return pod_metrics

#     except Exception as e:
#         print(f"ERROR fetching k8s metrics: {str(e)}")
#         return []


from kubernetes import client, config
from kubernetes.client.rest import ApiException
from connector.database.postgresConnector import get_db_pool, DBConnectionError
import asyncio


def _load_k8s_config():
    """Load Kubernetes config (in-cluster or local kubeconfig)."""
    try:
        config.load_incluster_config()
    except config.config_exception.ConfigException:
        config.load_kube_config()


async def get_pod_details(namespace: str):
    """
    Get total CPU and memory usage for a namespace as percentage.
    Compares actual usage (metrics.k8s.io) vs requests/limits (CoreV1Api).
    """
    try:
        print("inside pod details")
        _load_k8s_config()
        print("k8s config loaded")

        # Get actual usage from metrics API
        metrics_api = client.CustomObjectsApi()
        core_api = client.CoreV1Api()

        print(f"Fetching pods for namespace: {namespace}")

        # First get pods (this is more likely to succeed)
        try:
            pods = core_api.list_namespaced_pod(namespace=namespace)
            print(f"Found {len(pods.items)} pods in namespace {namespace}")
        except ApiException as e:
            print(f"ERROR listing pods: status={e.status}, reason={e.reason}")
            return {"namespace": namespace, "cpu_percent": 0, "memory_percent": 0}

        # Then try to get metrics (may fail if metrics-server not available)
        print(f"Fetching metrics for namespace: {namespace}")
        try:
            metrics_response = metrics_api.list_namespaced_custom_object(
                group="metrics.k8s.io",
                version="v1beta1",
                namespace=namespace,
                plural="pods"
            )
            print(f"Found metrics for {len(metrics_response.get('items', []))} pods")
        except ApiException as e:
            print(f"ERROR fetching metrics API: status={e.status}, reason={e.reason}")
            # Metrics not available - return 0%
            return {"namespace": namespace, "cpu_percent": 0, "memory_percent": 0}

        # Calculate total requests/limits from pod specs
        total_cpu_request = 0
        total_memory_request = 0
        total_cpu_limit = 0
        total_memory_limit = 0

        for pod in pods.items:
            for container in (pod.spec.containers or []):
                resources = container.resources or client.V1ResourceRequirements()
                requests = resources.requests or {}
                limits = resources.limits or {}

                total_cpu_request += _parse_cpu(requests.get("cpu", "0"))
                total_memory_request += _parse_memory(requests.get("memory", "0"))
                total_cpu_limit += _parse_cpu(limits.get("cpu", "0"))
                total_memory_limit += _parse_memory(limits.get("memory", "0"))

        print(f"Total CPU Request: {total_cpu_request}m, Total Memory Request: {total_memory_request}Mi")
        print(f"Total CPU Limit: {total_cpu_limit}m, Total Memory Limit: {total_memory_limit}Mi")

        # Calculate actual usage from metrics
        total_cpu_used = 0
        total_memory_used = 0

        for pod in metrics_response.get("items", []):
            for container in pod.get("containers", []):
                usage = container.get("usage", {})
                total_cpu_used += _parse_cpu(usage.get("cpu", "0"))
                total_memory_used += _parse_memory(usage.get("memory", "0"))

        # Calculate percentages (use request as baseline, fallback to limit)
        cpu_baseline = total_cpu_request if total_cpu_request > 0 else total_cpu_limit
        memory_baseline = total_memory_request if total_memory_request > 0 else total_memory_limit

        print(f"Total CPU Used: {total_cpu_used}m, Total Memory Used: {total_memory_used}Mi")
        print(f"CPU Baseline: {cpu_baseline}m, Memory Baseline: {memory_baseline}Mi")

        cpu_percent = round((total_cpu_used / cpu_baseline) * 100, 2) if cpu_baseline > 0 else 0
        memory_percent = round((total_memory_used / memory_baseline) * 100, 2) if memory_baseline > 0 else 0

        print(f"CPU Percent: {cpu_percent}%, Memory Percent: {memory_percent}%")

        return {
            "namespace": namespace,
            "cpu_percent": cpu_percent,
            "memory_percent": memory_percent,
        }

    except ApiException as e:
        if e.status in (403, 404):
            return {"namespace": namespace, "cpu_percent": 0, "memory_percent": 0}
        print(f"ERROR fetching pod details: {str(e)}")
        return {"namespace": namespace, "cpu_percent": 0, "memory_percent": 0}

    except Exception as e:
        print(f"ERROR fetching pod details: {str(e)}")
        return {"namespace": namespace, "cpu_percent": 0, "memory_percent": 0}


def _parse_cpu(value: str) -> int:
    """Parse CPU value to millicores (m)."""
    if not value:
        return 0
    value = str(value)
    if value.endswith("n"):
        return int(value[:-1]) // 1000000
    if value.endswith("m"):
        return int(value[:-1])
    return int(float(value) * 1000)


def _parse_memory(value: str) -> int:
    """Parse memory value to bytes."""
    if not value:
        return 0
    value = str(value)
    units = {"Ki": 1024, "Mi": 1024**2, "Gi": 1024**3, "Ti": 1024**4}
    for unit, multiplier in units.items():
        if value.endswith(unit):
            return int(value[:-len(unit)]) * multiplier
    if value.endswith("K"):
        return int(value[:-1]) * 1000
    if value.endswith("M"):
        return int(value[:-1]) * 1000**2
    if value.endswith("G"):
        return int(value[:-1]) * 1000**3
    return int(value)

async def get_cluster_metrics():
    """
    Get entire cluster CPU and memory usage as percentage.
    Compares actual node usage vs total node capacity.
    For SaaS Dedicated deployments.
    """
    try:
        _load_k8s_config()
        print("k8s config loaded for cluster metrics")

        metrics_api = client.CustomObjectsApi()
        core_api = client.CoreV1Api()

        # Get node metrics (actual usage)
        print("Fetching node metrics...")
        try:
            node_metrics = metrics_api.list_cluster_custom_object(
                group="metrics.k8s.io",
                version="v1beta1",
                plural="nodes"
            )
            nodes = core_api.list_node()
        except ApiException as e:
            print(f"ERROR fetching cluster data: status={e.status}, reason={e.reason}")
            return {"cpu_percent": 0, "memory_percent": 0}

        # Calculate total capacity
        total_cpu_capacity = sum(_parse_cpu(n.status.capacity.get("cpu", "0")) for n in nodes.items)
        total_memory_capacity = sum(_parse_memory(n.status.capacity.get("memory", "0")) for n in nodes.items)

        # Calculate actual usage
        total_cpu_used = sum(_parse_cpu(n.get("usage", {}).get("cpu", "0")) for n in node_metrics.get("items", []))
        total_memory_used = sum(_parse_memory(n.get("usage", {}).get("memory", "0")) for n in node_metrics.get("items", []))

        # Calculate percentages
        cpu_percent = round((total_cpu_used / total_cpu_capacity) * 100, 2) if total_cpu_capacity > 0 else 0
        memory_percent = round((total_memory_used / total_memory_capacity) * 100, 2) if total_memory_capacity > 0 else 0

        return {
            "cpu_percent": cpu_percent,
            "memory_percent": memory_percent,
        }

    except ApiException as e:
        if e.status in (403, 404):
            return {"cpu_percent": 0, "memory_percent": 0}
        print(f"ERROR fetching cluster metrics: {str(e)}")
        return {"cpu_percent": 0, "memory_percent": 0}

    except Exception as e:
        print(f"ERROR fetching cluster metrics: {str(e)}")
        return {"cpu_percent": 0, "memory_percent": 0}


def _format_bytes(size_bytes: int) -> str:
    """Convert bytes to human-readable format (KB, MB, GB, TB)."""
    if size_bytes == 0:
        return "0 B"

    units = ["B", "KB", "MB", "GB", "TB"]
    unit_index = 0
    size = float(size_bytes)

    while size >= 1024 and unit_index < len(units) - 1:
        size /= 1024
        unit_index += 1

    return f"{size:.2f} {units[unit_index]}"

async def get_database_size(db_name: str):
    try:
        db_pool = await get_db_pool()

        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))

        size_query = "SELECT pg_database_size($1) AS size"

        async with db_pool.acquire() as connection:
            result = await connection.fetchrow(size_query, db_name)

        size_bytes = result["size"] if result else 0
        return _format_bytes(size_bytes)

    except Exception as e:
        print(f"ERROR fetching DB size for {db_name}: {str(e)}")
        return "0 B"

async def get_tenant_metrics(tenant_name: str, deployment_type: str ):
    """
    Get tenant metrics based on deployment type.
    - SaaS Shared: namespace-level CPU/memory usage
    - SaaS Dedicated: entire cluster CPU/memory usage
    """
    try:
        print(f"get_tenant_metrics called with tenant_name={tenant_name}, deployment_type={deployment_type}")
        db_name = tenant_name.lower().replace(" ", "_")
        namespace = db_name

        # Determine which metrics to fetch based on deployment type
        if deployment_type == "SaaS – Shared":
            print("Using namespace-level metrics (SaaS Shared)")
            db_size, resource_metrics = await asyncio.gather(
                get_database_size(db_name),
                get_pod_details(namespace)
            )
        else:
            # SaaS Dedicated - cluster level
            print("Using cluster-level metrics (SaaS Dedicated)")
            db_size, resource_metrics = await asyncio.gather(
                get_database_size(db_name),
                get_cluster_metrics()
            )

        return {
            "db_storage": db_size,
            "resource_metrics": resource_metrics
        }

    except Exception as e:
        print(f"ERROR fetching tenant metrics: {str(e)}")
        return {
            "db_storage": 0,
            "resource_metrics": {}
        }
