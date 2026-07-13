import os
import json
import base64
import httpx
import yaml
import tarfile
import io
import urllib.parse
import asyncio
import traceback
from asyncpg import Pool

from kubernetes import config, client
from kubernetes.dynamic import DynamicClient
from kubernetes.client import api_client
from kubernetes.client.rest import ApiException

from connector.database.postgresConnector import get_db_pool, DBConnectionError
from resolvers.query.fetchSCMConfigQuery import fetch_scmConfig
from services.llmconfigService import get_llm_config
from services.encryption.encryptionData import decrypt_key


AZURE_OPENAI_API_VERSION = os.getenv("AZURE_OPENAI_API_VERSION", "2024-02-01")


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

    except Exception as e:
        print(f"[Cleanup Error] {e}")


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
        return row["auth_value"] if row else None


def build_llm_secret_body(agent_name, llm_cfg, auth_value):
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
            parsed.netloc: {
                "username": username,
                "password": password,
                "auth": auth
            }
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
        return f"{name} updated"
    except ApiException as e:
        if e.status == 404:
            core_v1.create_namespaced_secret(namespace=namespace, body=secret_body)
            return f"{name} created"
        raise


def inject_deployment_runtime_values(manifest, agent_name):
    if manifest.get("kind") != "Deployment":
        return manifest

    spec = manifest.setdefault("spec", {})
    template = spec.setdefault("template", {})
    pod_spec = template.setdefault("spec", {})

    pod_spec.setdefault("imagePullSecrets", []).append({"name": f"{agent_name}-gcr"})

    for c in pod_spec.get("containers", []):
        c.setdefault("envFrom", []).append(
            {"secretRef": {"name": f"{agent_name}-secret"}}
        )

    return manifest


def build_service_endpoint_url(agent_name: str, namespace: str, port: int, route: str = "") -> str:
    clean_route = (route or "").strip("/")
    base_url = f"http://{agent_name}.{namespace}.svc.cluster.local:{port}"
    return f"{base_url}/{clean_route}" if clean_route else base_url


def extract_service_port(service_manifest: dict):
    if service_manifest.get("kind") != "Service":
        return None

    ports = service_manifest.get("spec", {}).get("ports", [])
    if not ports:
        return None

    port = ports[0].get("port")
    return int(port) if port is not None else None


async def deploy_to_kubernetes(info, input_data: dict):
    namespace = input_data.get("namespace")
    repo_url = input_data.get("repo_url")
    branch = input_data.get("branch")
    agent_name = input_data.get("agent_name")
    auth_type = input_data.get("auth_type")
    route = input_data.get("route")

    try:
        scm = await fetch_scmConfig(None, info)

        if scm.status_code != 200:
            return {
                "status_code": 500,
                "status_message": "SCM fetch failed",
                "endpoint": None,
                "data": None
            }

        token = scm.data[0].token_name.strip()

        clean_url = repo_url.replace(".git", "").rstrip("/")
        parsed = urllib.parse.urlparse(clean_url)

        path_parts = parsed.path.strip("/").split("/")

        if path_parts and path_parts[0] == "gitlab":
            path_parts = path_parts[1:]

        project_path = "/".join(path_parts)
        encoded_project = urllib.parse.quote(project_path, safe="")

        base_url = f"{parsed.scheme}://{parsed.netloc}/gitlab"

        archive_url = (
            f"{base_url}/api/v4/projects/"
            f"{encoded_project}/repository/archive.tar.gz?sha={branch}"
        )

        async with httpx.AsyncClient() as client_http:
            response = await client_http.get(
                archive_url,
                headers={"PRIVATE-TOKEN": token}
            )

        if response.status_code != 200:
            raise RuntimeError(
                f"Repo download failed | Status: {response.status_code} | {response.text}"
            )

        tar = tarfile.open(fileobj=io.BytesIO(response.content), mode="r:gz")

        config.load_incluster_config()

        dyn = DynamicClient(api_client.ApiClient())
        core = client.CoreV1Api()

        try:
            core.read_namespace(namespace)
        except ApiException:
            core.create_namespace(
                client.V1Namespace(
                    metadata=client.V1ObjectMeta(name=namespace)
                )
            )

        pool = await get_db_pool()

        llm_configs = await get_llm_config(pool)
        if not llm_configs:
            raise RuntimeError("No LLM config found")

        llm_cfg = llm_configs[0]

        auth_value = await get_auth_value(pool, agent_name, auth_type)

        if not auth_value:
            raise RuntimeError(
                f"Auth token not found for agent_name={agent_name}, auth_type={auth_type}"
            )

        create_or_update_secret(
            core,
            namespace,
            build_llm_secret_body(agent_name, llm_cfg, auth_value)
        )

        create_or_update_secret(
            core,
            namespace,
            build_docker_registry_secret_body(agent_name, repo_url, "oauth2", token)
        )

        applied_deployments = []
        service_port = None

        for member in tar.getmembers():
            if not member.name.endswith((".yaml", ".yml")):
                continue

            file_obj = tar.extractfile(member)
            if not file_obj:
                continue

            docs = yaml.safe_load_all(file_obj.read().decode())

            for m in docs:
                if not m:
                    continue

                m.setdefault("metadata", {})
                m["metadata"]["namespace"] = namespace

                m = inject_deployment_runtime_values(m, agent_name)

                if m.get("kind") == "Service" and service_port is None:
                    service_port = extract_service_port(m)

                res = dyn.resources.get(
                    api_version=m["apiVersion"],
                    kind=m["kind"]
                )

                try:
                    res.patch(
                        name=m["metadata"]["name"],
                        namespace=namespace,
                        body=m
                    )
                except ApiException:
                    res.create(body=m, namespace=namespace)

                if m["kind"] == "Deployment":
                    applied_deployments.append(m["metadata"]["name"])

        if not service_port:
            raise RuntimeError("Service port not found in service YAML")

        service_endpoint = build_service_endpoint_url(
            agent_name=agent_name,
            namespace=namespace,
            port=service_port,
            route=route,
        )

        return {
            "status_code": 200,
            "status_message": "Deployment successful",
            "endpoint": service_endpoint,
            "data": ",".join(applied_deployments)
        }

    except Exception as e:
        return {
            "status_code": 500,
            "status_message": str(e),
            "endpoint": None,
            "data": traceback.format_exc()
        }

    finally:
        if namespace:
            print(f"[Cleanup] Waiting before deleting namespace: {namespace}")
            asyncio.create_task(delete_namespace_async(namespace))
