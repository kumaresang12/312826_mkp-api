import graphene
import httpx
import yaml
import traceback
import tarfile
import io
import urllib.parse
import asyncio

from kubernetes import config, client
from kubernetes.dynamic import DynamicClient
from kubernetes.client import api_client
from kubernetes.client.rest import ApiException

from resolvers.query.fetchSCMConfigQuery import fetch_scmConfig

from schemas.graphql.kubernetesDeploymentSchema import (
    KubernetesDeploymentInput,
    KubernetesDeploymentOutput,
)


class KubernetesDeployment(graphene.Mutation):
    class Arguments:
        input = KubernetesDeploymentInput(required=True)

    Output = KubernetesDeploymentOutput

    async def mutate(self, info, input):
        try:
            # Fetch SCM Config
            scm_response = await fetch_scmConfig(None, info)

            if scm_response.status_code != 200 or not scm_response.data:
                return KubernetesDeploymentOutput(
                    status_code=500,
                    status_message="Failed to fetch SCM configuration",
                    data=None,
                )
            scm_config = scm_response.data[0]
            personal_access_token = scm_config.token_name.strip()

            if not personal_access_token:
                return KubernetesDeploymentOutput(
                    status_code=500,
                    status_message="SCM token not found",
                    data=None,
                )

            # Extract GitLab project details
            clean_url = input.repo_url.replace(".git", "")
            parsed = urllib.parse.urlparse(clean_url)

            path_parts = parsed.path.strip("/").split("/")
            gitlab_root = path_parts[0]
            gitlab_base = f"{parsed.scheme}://{parsed.netloc}/{gitlab_root}"
            project_path = "/".join(path_parts[1:])
            encoded_project = urllib.parse.quote(project_path, safe="")

            headers = {"PRIVATE-TOKEN": personal_access_token}

            archive_url = (
                f"{gitlab_base}/api/v4/projects/"
                f"{encoded_project}/repository/archive.tar.gz"
                f"?sha={input.branch}"
            )

            async with httpx.AsyncClient(timeout=60.0) as http_client:
                response = await http_client.get(archive_url, headers=headers)

            if response.status_code != 200:
                return KubernetesDeploymentOutput(
                    status_code=response.status_code,
                    status_message="Failed to download repository",
                    data=response.text,
                )

            tar = tarfile.open(fileobj=io.BytesIO(response.content), mode="r:gz")

            # Connect to Kubernetes cluster
            config.load_incluster_config()

            api_client_instance = api_client.ApiClient()
            dynamic_client = DynamicClient(api_client_instance)
            core_v1 = client.CoreV1Api()
            apps_v1 = client.AppsV1Api()

            # Ensure Namespace Exists
            try:
                core_v1.read_namespace(input.namespace)
            except ApiException as e:
                if e.status == 404:
                    ns_body = client.V1Namespace(
                        metadata=client.V1ObjectMeta(name=input.namespace)
                    )
                    core_v1.create_namespace(ns_body)
                else:
                    raise

            applied_resources = []
            applied_deployments = []

            # Apply YAML manifests
            for member in tar.getmembers():
                if member.name.endswith((".yaml", ".yml")):

                    file_obj = tar.extractfile(member)
                    if not file_obj:
                        continue

                    file_content = file_obj.read()
                    documents = list(yaml.safe_load_all(file_content))

                    for manifest in documents:
                        if not manifest:
                            continue

                        kind = manifest.get("kind")
                        api_version = manifest.get("apiVersion")
                        metadata = manifest.get("metadata", {})
                        name = metadata.get("name")

                        if not kind or not api_version or not name:
                            continue

                        manifest.setdefault("metadata", {})
                        manifest["metadata"]["namespace"] = input.namespace

                        resource = dynamic_client.resources.get(
                            api_version=api_version,
                            kind=kind,
                        )

                        if kind == "ServiceAccount":
                            try:
                                resource.create(
                                    body=manifest,
                                    namespace=input.namespace,
                                )
                                applied_resources.append(f"{kind}/{name} created")

                            except ApiException as e:
                                if e.status == 409:
                                    applied_resources.append(
                                        f"{kind}/{name} already exists"
                                    )
                                else:
                                    raise

                        else:
                            try:
                                resource.patch(
                                    name=name,
                                    namespace=input.namespace,
                                    body=manifest,
                                )
                                applied_resources.append(f"{kind}/{name} updated")

                            except ApiException as e:
                                if e.status == 404:
                                    resource.create(
                                        body=manifest,
                                        namespace=input.namespace,
                                    )
                                    applied_resources.append(
                                        f"{kind}/{name} created"
                                    )
                                else:
                                    raise

                        if kind == "Deployment":
                            applied_deployments.append(name)

            # Deployment Validation
            timeout_seconds = 120
            interval = 5

            for deployment_name in applied_deployments:
                elapsed = 0

                while elapsed < timeout_seconds:

                    dep_status = apps_v1.read_namespaced_deployment_status(
                        name=deployment_name,
                        namespace=input.namespace,
                    )

                    replicas = dep_status.status.replicas or 0
                    ready_replicas = dep_status.status.ready_replicas or 0

                    if replicas > 0 and ready_replicas == replicas:
                        break

                    pods = core_v1.list_namespaced_pod(
                        namespace=input.namespace,
                        label_selector=f"app={deployment_name}"
                    )

                    for pod in pods.items:
                        if not pod.status.container_statuses:
                            continue

                        for container_status in pod.status.container_statuses:
                            state = container_status.state

                            if state.waiting:
                                reason = state.waiting.reason

                                if reason in [
                                    "CrashLoopBackOff",
                                    "ImagePullBackOff",
                                    "ErrImagePull"
                                ]:
                                    events = core_v1.list_namespaced_event(
                                        namespace=input.namespace,
                                        field_selector=f"involvedObject.name={pod.metadata.name}"
                                    )

                                    event_messages = [
                                        event.message for event in events.items
                                    ]

                                    return KubernetesDeploymentOutput(
                                        status_code=500,
                                        status_message=f"Deployment failed: {reason}",
                                        data=str(event_messages),
                                    )

                    await asyncio.sleep(interval)
                    elapsed += interval

                if elapsed >= timeout_seconds:
                    return KubernetesDeploymentOutput(
                        status_code=500,
                        status_message=f"Deployment {deployment_name} failed to become ready",
                        data="Timeout waiting for pods",
                    )

            return KubernetesDeploymentOutput(
                status_code=200,
                status_message="Deployment completed successfully",
                data=str(applied_resources),
            )

        except Exception as e:
            return KubernetesDeploymentOutput(
                status_code=500,
                status_message=str(e),
                data=traceback.format_exc(),
            )

        #namepsace cleanup
        finally:
            try:
                core_v1.delete_namespace(input.namespace)
            except Exception:
                pass
