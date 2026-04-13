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
import logging

from asyncpg import Pool
from kubernetes import config, client
from kubernetes.dynamic import DynamicClient
from kubernetes.client import api_client
from kubernetes.client.rest import ApiException

from connector.database.postgresConnector import get_db_pool, DBConnectionError
from resolvers.query.fetchSCMConfigQuery import fetch_scmConfig
from services.llmconfigService import get_llm_config
from services.encryption.encryptionData import decrypt_key

from schemas.graphql.packageDeploymentSchema import (
    PackageDeploymentOutput,
)

logger = logging.getLogger(__name__)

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
        return row["auth_value"] if row and row["auth_value"] else None


def build_llm_secret_body(agent_name: str, llm_cfg, auth_value: str):
    if not auth_value:
        raise RuntimeError("auth_value is None - cannot create secret")
    
    decrypted_api_key, ok2 = decrypt_key(auth_value)
    if not ok2:
        raise RuntimeError("Failed to decrypt API_KEY")

    return client.V1Secret(
        metadata=client.V1ObjectMeta(name=f"{agent_name}-secret"),
        type="Opaque",
        string_data={
            "AZURE_OPENAI_API_KEY": llm_cfg.token,
            "AZURE_OPENAI_ENDPOINT": llm_cfg.endpoint,
            "AZURE_OPENAI_DEPLOYMENT_NAME": llm_cfg.model,
            "AZURE_OPENAI_API_VERSION": AZURE_OPENAI_API_VERSION,
            "API_KEY": decrypted_api_key,
        },
    )


def build_docker_registry_secret_body(agent_name, registry_url, username, password):
    clean_registry_url = registry_url.replace(".git", "").rstrip("/")
    parsed = urllib.parse.urlparse(clean_registry_url)

    auth = base64.b64encode(f"{username}:{password}".encode()).decode()

    docker_config = {
        "auths": {
            parsed.netloc: {"username": username, "password": password, "auth": auth},
            clean_registry_url: {"username": username, "password": password, "auth": auth},
        }
    }

    return client.V1Secret(
        metadata=client.V1ObjectMeta(name=f"{agent_name}-gcr"),
        type="kubernetes.io/dockerconfigjson",
        string_data={".dockerconfigjson": json.dumps(docker_config)},
    )


def create_or_update_secret(core_v1, namespace, secret_body):
    name = secret_body.metadata.name
    try:
        core_v1.read_namespaced_secret(name=name, namespace=namespace)
        core_v1.patch_namespaced_secret(name=name, namespace=namespace, body=secret_body)
        return f"Secret {name} updated"
    except ApiException as e:
        if e.status == 404:
            core_v1.create_namespaced_secret(namespace=namespace, body=secret_body)
            return f"Secret {name} created"
        raise


def inject_deployment_runtime_values(manifest, agent_name):
    if manifest.get("kind") != "Deployment":
        return manifest

    pod_spec = manifest.setdefault("spec", {}).setdefault("template", {}).setdefault("spec", {})

    pull_secrets = pod_spec.setdefault("imagePullSecrets", [])
    if not any(s.get("name") == f"{agent_name}-gcr" for s in pull_secrets):
        pull_secrets.append({"name": f"{agent_name}-gcr"})

    def add_env(container):
        env_from = container.setdefault("envFrom", [])
        if not any(e.get("secretRef", {}).get("name") == f"{agent_name}-secret" for e in env_from):
            env_from.append({"secretRef": {"name": f"{agent_name}-secret"}})

    for c in pod_spec.get("containers", []) or []:
        add_env(c)

    for c in pod_spec.get("initContainers", []) or []:
        add_env(c)

    return manifest

async def run_deployment(info, input):
    deployment_logs = []

    try:
        scm_response = await fetch_scmConfig(None, info)

        if scm_response.status_code != 200 or not scm_response.data:
            logger.error("SCM config fetch failed")
            return

        scm_config = scm_response.data[0]
        token = scm_config.token_name.strip()

        clean_url = input.repo_url.replace(".git", "").rstrip("/")
        parsed = urllib.parse.urlparse(clean_url)
        path_parts = parsed.path.strip("/").split("/")

        gitlab_root = path_parts[0]
        gitlab_base = f"{parsed.scheme}://{parsed.netloc}/{gitlab_root}"
        project_path = "/".join(path_parts[1:])
        encoded_project = urllib.parse.quote(project_path, safe="")

        archive_url = f"{gitlab_base}/api/v4/projects/{encoded_project}/repository/archive.tar.gz?sha={input.branch}"

        async with httpx.AsyncClient(timeout=60.0) as client_http:
            response = await client_http.get(archive_url, headers={"PRIVATE-TOKEN": token})

        if response.status_code != 200:
            logger.error("Repo download failed")
            return

        tar = tarfile.open(fileobj=io.BytesIO(response.content), mode="r:gz")

        config.load_incluster_config()

        dyn_client = DynamicClient(api_client.ApiClient())
        core_v1 = client.CoreV1Api()
        apps_v1 = client.AppsV1Api()

        try:
            core_v1.read_namespace(input.namespace)
        except ApiException as e:
            if e.status == 404:
                core_v1.create_namespace(client.V1Namespace(metadata=client.V1ObjectMeta(name=input.namespace)))

        pool = await get_db_pool()
        if isinstance(pool, DBConnectionError):
            raise RuntimeError(pool.error)

        llm_configs = await get_llm_config(pool)
        azure_cfg = next(cfg for cfg in llm_configs if cfg.provider.lower().startswith("azure"))

        auth_value = await get_auth_value(pool, input.agent_name, input.auth_type)

        create_or_update_secret(core_v1, input.namespace,
            build_llm_secret_body(input.agent_name, azure_cfg, auth_value))

        create_or_update_secret(core_v1, input.namespace,
            build_docker_registry_secret_body(input.agent_name, clean_url, "oauth2", token))

        deployments = []

        for member in tar.getmembers():
            if not member.name.endswith((".yaml", ".yml")):
                continue

            content = tar.extractfile(member).read().decode()
            for manifest in yaml.safe_load_all(content):
                if not manifest:
                    continue

                manifest["metadata"]["namespace"] = input.namespace
                manifest = inject_deployment_runtime_values(manifest, input.agent_name)

                resource = dyn_client.resources.get(
                    api_version=manifest["apiVersion"],
                    kind=manifest["kind"],
                )

                try:
                    resource.patch(name=manifest["metadata"]["name"],
                                   namespace=input.namespace, body=manifest)
                except ApiException as e:
                    if e.status == 404:
                        resource.create(body=manifest, namespace=input.namespace)
                    else:
                        raise

                if manifest["kind"] == "Deployment":
                    deployments.append(manifest["metadata"]["name"])

        for name in deployments:
            for _ in range(24):
                status = apps_v1.read_namespaced_deployment_status(name, input.namespace)
                if (status.status.ready_replicas or 0) == (status.status.replicas or 0):
                    break
                await asyncio.sleep(5)

        logger.info("Deployment completed")

    except Exception:
        logger.error("Deployment failed", exc_info=True)


async def deploy_package(info, input) -> PackageDeploymentOutput:
    try:
        asyncio.create_task(run_deployment(info, input))

        return PackageDeploymentOutput(
            status_code=200,
            status_message="Deployment triggered",
            data="Deployment is running in background",
        )

    except Exception as e:
        return PackageDeploymentOutput(
            status_code=500,
            status_message="Failed to trigger deployment",
            data=str(e),
        )
