import httpx
import yaml
import tarfile
import io
import urllib.parse
import asyncio
import traceback

from kubernetes import config, client
from kubernetes.dynamic import DynamicClient
from kubernetes.client import api_client
from kubernetes.client.rest import ApiException

from resolvers.query.fetchSCMConfigQuery import fetch_scmConfig


async def delete_namespace_async(namespace: str):
    try:
        config.load_incluster_config()
        core_v1 = client.CoreV1Api()

        print(f"[Cleanup] Deleting namespace: {namespace}")
        core_v1.delete_namespace(namespace)

        for _ in range(60):
            try:
                core_v1.read_namespace(namespace)
                await asyncio.sleep(2)
            except ApiException as e:
                if e.status == 404:
                    print(f"[Cleanup] Namespace {namespace} deleted")
                    return

        print(f"[Cleanup] Timeout deleting namespace {namespace}")

    except Exception as e:
        print(f"[Cleanup Error] {e}")


async def deploy_to_kubernetes(info, input_data: dict):
    namespace = input_data.get("namespace")

    try:
        # Fetch SCM Config
        scm_response = await fetch_scmConfig(None, info)

        if scm_response.status_code != 200 or not scm_response.data:
            return {
                "status_code": 500,
                "status_message": "Failed to fetch SCM configuration",
            }

        scm_config = scm_response.data[0]
        token = scm_config.token_name.strip()

        if not token:
            return {
                "status_code": 500,
                "status_message": "SCM token not found",
            }

        # GitLab parsing
        clean_url = input_data["repo_url"].replace(".git", "")
        parsed = urllib.parse.urlparse(clean_url)

        path_parts = parsed.path.strip("/").split("/")
        gitlab_root = path_parts[0]
        gitlab_base = f"{parsed.scheme}://{parsed.netloc}/{gitlab_root}"
        project_path = "/".join(path_parts[1:])
        encoded_project = urllib.parse.quote(project_path, safe="")

        archive_url = (
            f"{gitlab_base}/api/v4/projects/"
            f"{encoded_project}/repository/archive.tar.gz"
            f"?sha={input_data['branch']}"
        )

        headers = {"PRIVATE-TOKEN": token}

        async with httpx.AsyncClient(timeout=60.0) as http_client:
            response = await http_client.get(archive_url, headers=headers)

        if response.status_code != 200:
            return {
                "status_code": response.status_code,
                "status_message": "Failed to download repository",
                "data": response.text,
            }

        tar = tarfile.open(fileobj=io.BytesIO(response.content), mode="r:gz")

        # Kubernetes setup
        config.load_incluster_config()

        api_client_instance = api_client.ApiClient()
        dynamic_client = DynamicClient(api_client_instance)
        core_v1 = client.CoreV1Api()
        apps_v1 = client.AppsV1Api()

        # Namespace
        try:
            core_v1.read_namespace(namespace)
        except ApiException as e:
            if e.status == 404:
                core_v1.create_namespace(
                    client.V1Namespace(
                        metadata=client.V1ObjectMeta(name=namespace)
                    )
                )
            else:
                raise

        applied_resources = []
        deployments = []

        # Apply manifests
        for member in tar.getmembers():
            if member.name.endswith((".yaml", ".yml")):
                file_obj = tar.extractfile(member)
                if not file_obj:
                    continue

                documents = list(yaml.safe_load_all(file_obj.read()))

                for manifest in documents:
                    if not manifest:
                        continue

                    kind = manifest.get("kind")
                    api_version = manifest.get("apiVersion")
                    name = manifest.get("metadata", {}).get("name")

                    if not kind or not api_version or not name:
                        continue

                    manifest.setdefault("metadata", {})
                    manifest["metadata"]["namespace"] = namespace

                    resource = dynamic_client.resources.get(
                        api_version=api_version,
                        kind=kind,
                    )

                    try:
                        resource.patch(
                            name=name,
                            namespace=namespace,
                            body=manifest,
                        )
                        applied_resources.append(f"{kind}/{name} updated")

                    except ApiException as e:
                        if e.status == 404:
                            resource.create(
                                body=manifest,
                                namespace=namespace,
                            )
                            applied_resources.append(f"{kind}/{name} created")
                        else:
                            raise

                    if kind == "Deployment":
                        deployments.append(name)

        # Deployment validation
        for dep in deployments:
            for _ in range(24): 
                status = apps_v1.read_namespaced_deployment_status(
                    name=dep,
                    namespace=namespace,
                )

                if (
                    status.status.replicas
                    and status.status.ready_replicas == status.status.replicas
                ):
                    break

                await asyncio.sleep(5)
            else:
                return {
                    "status_code": 500,
                    "status_message": f"{dep} not ready",
                }

        return {
            "status_code": 200,
            "status_message": "Deployment successful",
            "data": str(applied_resources),
        }

    except Exception as e:
        return {
            "status_code": 500,
            "status_message": str(e),
            "data": traceback.format_exc(),
        }

    finally:
        try:
            asyncio.create_task(delete_namespace_async(namespace))
        except Exception as e:
            print(f"[Cleanup Trigger Error] {e}")
