import os
import io
import json
import yaml
import httpx
import base64
import tarfile
import asyncio
import traceback
import urllib.parse
import base64

from asyncpg import Pool
from kubernetes import config, client
from kubernetes.dynamic import DynamicClient
from kubernetes.client import api_client
from kubernetes.client.rest import ApiException

from connector.database.postgresConnector import get_db_pool, DBConnectionError
from resolvers.query.fetchSCMConfigQuery import fetch_scmConfig
from services.llmconfigService import get_llm_config

from schemas.graphql.packageDeploymentSchema import (
    PackageDeploymentOutput,
)

AZURE_OPENAI_API_VERSION = os.getenv("AZURE_OPENAI_API_VERSION", "2024-02-01")


async def get_auth_value(pool: Pool, agent_name: str, auth_type: str):
    async with pool.acquire() as connection:
        query = """
            SELECT token AS auth_value
            FROM neump.agent_authentication
            WHERE agent_name = $1
              AND auth_type = $2
            LIMIT 1;
        """

        row = await connection.fetchrow(query, agent_name, auth_type)

        if not row or not row["auth_value"]:
            return None

        return row["auth_value"]


def build_llm_secret_body(
    agent_name: str,
    llm_cfg,
    auth_value: str,
) -> client.V1Secret:

    encoded_auth = base64.b64encode(auth_value.encode()).decode()
    return client.V1Secret(
        metadata=client.V1ObjectMeta(name=f"{agent_name}-secret"),
        type="Opaque",
        string_data={
            "AZURE_OPENAI_API_KEY": llm_cfg.token,
            "AZURE_OPENAI_ENDPOINT": llm_cfg.endpoint,
            "AZURE_OPENAI_DEPLOYMENT_NAME": llm_cfg.model,
            "AZURE_OPENAI_API_VERSION": AZURE_OPENAI_API_VERSION,
            "API_KEY": encoded_auth,
        },
    )


def build_docker_registry_secret_body(
    agent_name: str,
    registry_url: str,
    username: str,
    password: str,
) -> client.V1Secret:
    clean_registry_url = registry_url.replace(".git", "").rstrip("/")
    parsed = urllib.parse.urlparse(clean_registry_url)

    auth = base64.b64encode(
        f"{username}:{password}".encode("utf-8")
    ).decode("utf-8")

    docker_config = {
        "auths": {
            parsed.netloc: {
                "username": username,
                "password": password,
                "auth": auth,
            },
            clean_registry_url: {
                "username": username,
                "password": password,
                "auth": auth,
            },
        }
    }

    return client.V1Secret(
        metadata=client.V1ObjectMeta(name=f"{agent_name}-gcr"),
        type="kubernetes.io/dockerconfigjson",
        string_data={
            ".dockerconfigjson": json.dumps(docker_config)
        },
    )


def create_or_update_secret(
    core_v1: client.CoreV1Api,
    namespace: str,
    secret_body: client.V1Secret,
) -> str:
    secret_name = secret_body.metadata.name

    try:
        core_v1.read_namespaced_secret(name=secret_name, namespace=namespace)
        core_v1.patch_namespaced_secret(
            name=secret_name,
            namespace=namespace,
            body=secret_body,
        )
        return f"Secret {secret_name} updated"

    except ApiException as e:
        if e.status == 404:
            core_v1.create_namespaced_secret(
                namespace=namespace,
                body=secret_body,
            )
            return f"Secret {secret_name} created"
        raise


def inject_deployment_runtime_values(
    manifest: dict,
    agent_name: str,
) -> dict:
    if manifest.get("kind") != "Deployment":
        return manifest

    spec = manifest.setdefault("spec", {})
    template = spec.setdefault("template", {})
    pod_spec = template.setdefault("spec", {})

    existing_pull_secrets = pod_spec.setdefault("imagePullSecrets", [])
    existing_pull_secret_names = {
        item.get("name")
        for item in existing_pull_secrets
        if isinstance(item, dict) and item.get("name")
    }

    if f"{agent_name}-gcr" not in existing_pull_secret_names:
        existing_pull_secrets.append({"name": f"{agent_name}-gcr"})

    def add_env_from(container_obj: dict):
        env_from = container_obj.setdefault("envFrom", [])

        already_present = any(
            isinstance(item, dict)
            and item.get("secretRef", {}).get("name") == f"{agent_name}-secret"
            for item in env_from
        )

        if not already_present:
            env_from.append(
                {
                    "secretRef": {
                        "name": f"{agent_name}-secret"
                    }
                }
            )

    for container_obj in pod_spec.get("containers", []) or []:
        add_env_from(container_obj)

    for container_obj in pod_spec.get("initContainers", []) or []:
        add_env_from(container_obj)

    return manifest


async def deploy_package(info, input) -> PackageDeploymentOutput:
    core_v1 = None
    apps_v1 = None
    deployment_logs = []

    try:
        scm_response = await fetch_scmConfig(None, info)

        if scm_response.status_code != 200 or not scm_response.data:
            return PackageDeploymentOutput(
                status_code=500,
                status_message="Failed to fetch SCM configuration",
                data=None,
            )

        scm_config = scm_response.data[0]
        personal_access_token = scm_config.token_name.strip()

        if not personal_access_token:
            return PackageDeploymentOutput(
                status_code=500,
                status_message="SCM token not found",
                data=None,
            )

        clean_url = input.repo_url.replace(".git", "").rstrip("/")
        parsed = urllib.parse.urlparse(clean_url)

        path_parts = parsed.path.strip("/").split("/")
        if len(path_parts) < 2:
            return PackageDeploymentOutput(
                status_code=400,
                status_message="Invalid repository URL",
                data=input.repo_url,
            )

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
            return PackageDeploymentOutput(
                status_code=response.status_code,
                status_message="Failed to download repository",
                data=response.text,
            )

        tar = tarfile.open(fileobj=io.BytesIO(response.content), mode="r:gz")

        config.load_incluster_config()

        api_client_instance = api_client.ApiClient()
        dynamic_client = DynamicClient(api_client_instance)

        core_v1 = client.CoreV1Api()
        apps_v1 = client.AppsV1Api()

        try:
            core_v1.read_namespace(input.namespace)
            deployment_logs.append(f"Namespace {input.namespace} already exists")
        except ApiException as e:
            if e.status == 404:
                ns_body = client.V1Namespace(
                    metadata=client.V1ObjectMeta(name=input.namespace)
                )
                core_v1.create_namespace(ns_body)
                deployment_logs.append(f"Namespace {input.namespace} created")
            else:
                raise

        pool = await get_db_pool()

        if isinstance(pool, DBConnectionError):
            raise RuntimeError(pool.error)

        llm_configs = await get_llm_config(pool)

        if not llm_configs:
            raise RuntimeError("No LLM configs found")

        azure_cfg = next(
            (
                cfg
                for cfg in llm_configs
                if cfg.provider and cfg.provider.lower().startswith("azure")
            ),
            None,
        )

        if not azure_cfg:
            raise RuntimeError("Azure LLM config not found")

        auth_value = await get_auth_value(
            pool=pool,
            agent_name=input.agent_name,
            auth_type=input.auth_type,
        )

        if not auth_value:
            raise RuntimeError(
                f"Auth token not found for agent_name={input.agent_name} "
                f"and auth_type={input.auth_type}"
            )

        llm_secret_body = build_llm_secret_body(
            agent_name=input.agent_name,
            llm_cfg=azure_cfg,
            auth_value=auth_value,
        )
        deployment_logs.append(
            create_or_update_secret(
                core_v1=core_v1,
                namespace=input.namespace,
                secret_body=llm_secret_body,
            )
        )

        docker_secret_body = build_docker_registry_secret_body(
            agent_name=input.agent_name,
            registry_url=clean_url,
            username="oauth2",
            password=personal_access_token,
        )
        deployment_logs.append(
            create_or_update_secret(
                core_v1=core_v1,
                namespace=input.namespace,
                secret_body=docker_secret_body,
            )
        )

        applied_deployments = []

        for member in tar.getmembers():
            if not member.name.endswith((".yaml", ".yml")):
                continue

            file_obj = tar.extractfile(member)
            if not file_obj:
                continue

            file_content = file_obj.read().decode("utf-8")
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

                manifest = inject_deployment_runtime_values(
                    manifest=manifest,
                    agent_name=input.agent_name,
                )

                resource = dynamic_client.resources.get(
                    api_version=api_version,
                    kind=kind,
                )

                try:
                    resource.patch(
                        name=name,
                        namespace=input.namespace,
                        body=manifest,
                    )
                    deployment_logs.append(f"{kind}/{name} updated")

                except ApiException as e:
                    if e.status == 404:
                        resource.create(
                            body=manifest,
                            namespace=input.namespace,
                        )
                        deployment_logs.append(f"{kind}/{name} created")
                    else:
                        raise

                if kind == "Deployment":
                    applied_deployments.append(name)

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
                    deployment_logs.append(f"Deployment {deployment_name} ready")
                    break

                pods = core_v1.list_namespaced_pod(namespace=input.namespace)

                for pod in pods.items:
                    try:
                        log = core_v1.read_namespaced_pod_log(
                            name=pod.metadata.name,
                            namespace=input.namespace,
                            tail_lines=50,
                        )
                        deployment_logs.append(
                            f"Logs from {pod.metadata.name}:\n{log}"
                        )
                    except Exception:
                        pass

                await asyncio.sleep(interval)
                elapsed += interval

            if elapsed >= timeout_seconds:
                deployment_logs.append(
                    f"Deployment {deployment_name} failed to become ready"
                )

                return PackageDeploymentOutput(
                    status_code=500,
                    status_message="Deployment timeout",
                    data="\n".join(deployment_logs),
                )

        return PackageDeploymentOutput(
            status_code=200,
            status_message="Deployment completed successfully",
            data="\n".join(deployment_logs),
        )

    except Exception as e:
        deployment_logs.append(str(e))
        deployment_logs.append(traceback.format_exc())

        return PackageDeploymentOutput(
            status_code=500,
            status_message="Deployment failed",
            data="\n".join(deployment_logs),
        )
