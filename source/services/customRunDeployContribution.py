import asyncio
import os
import json
import base64
import httpx
from dotenv import load_dotenv
from services.websocketManagerService import ws_manager
from services.contributeService import update_data_object_store

if os.path.exists(".env"):
    load_dotenv()

async def execute_image_gen(*, repo_url, branch, token, image_name, image_tag, registry, registry_username, registry_password, user=None, contribution_id=None, runtime_name=None, runtime_type=None):
    image_gen_url = os.getenv("IMAGE_GEN_URL")
    base_url = image_gen_url.rstrip("/")
    build_url = f"{base_url}/build"

    payload = {
        "repo_url": repo_url,
        "branch": branch,
        "token": token,
        "image_name": image_name,
        "image_tag": image_tag,
        "registry": registry,
        "username": registry_username,
        "password": registry_password,
    }

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            build_response = await client.post(build_url, json=payload)
            if build_response.status_code >= 400:
                raise Exception(f"Build trigger failed: {build_response.text}")

            build_data = build_response.json()
            job_id = build_data.get("job_id")
            if not job_id:
                raise Exception("job_id not found in build response")

            status_url = f"{base_url}/build/{job_id}/status"
            result_url = f"{base_url}/build/{job_id}/result"

            max_attempts = 60
            poll_interval_seconds = 5
            build_succeeded = False

            for _ in range(max_attempts):
                status_response = await client.get(status_url)
                if status_response.status_code >= 400:
                    raise Exception(f"Status check failed: {status_response.text}")

                status_data = status_response.json()
                status = (status_data.get("status") or "").lower()
                print(f"Build status for {job_id}: {status}")

                if status == "succeeded":
                    result_response = await client.get(result_url)
                    if result_response.status_code >= 400:
                        raise Exception(f"Result fetch failed: {result_response.text}")

                    result_payload = result_response.json()
                    tech_stacks = result_payload.get("tech_stacks") or []
                    exposed_port = 0
                    if tech_stacks and isinstance(tech_stacks[0], dict):
                        exposed_port = tech_stacks[0].get("exposed_port") or 0

                    if user:
                        full_image_name = f"{registry}/{image_name}:{image_tag}"
                        await ws_manager.emit(
                            user=user,
                            payload={
                                "type": "image_generation_event",
                                "status": "succeeded",
                                "image_name": full_image_name,
                                "port": exposed_port,
                            },
                        )

                        if contribution_id:
                            image_manifest_update_response = await update_data_object_store(
                                file_path=f"contribution/agent/{contribution_id}/manifest/manifest.json",
                                file_name="manifest.json",
                                updates={
                                    "runtime": {
                                        "runtime_name": runtime_name,
                                        "language": "Python",
                                        "python_version": "3.11",
                                        "main_module": "NA",
                                        "port": exposed_port,
                                        "image": {
                                            "ref": full_image_name,
                                            "resources": {
                                                "cpu": "NA",
                                                "memory": "NA"
                                            },
                                            "timeouts": {
                                                "invoke_seconds": 0
                                            },
                                            "concurrency": {
                                                "max_in_flight": 0
                                            }
                                        },
                                        "runtime_platforms": {
                                            "supported": [
                                                "NA"
                                            ],
                                            "selected": runtime_type
                                        }
                                    }
                                }
                            )

                            image_manifest_payload = json.loads(image_manifest_update_response["upload_response"][0]["text"])
                            image_manifest_status_code = image_manifest_payload.get("status_code")
                            if image_manifest_status_code is not None and int(image_manifest_status_code) >= 400:
                                raise Exception("Runtime manifest update failed")
                    build_succeeded = True
                    break

                if status in {"failed", "error", "cancelled"}:
                    failure_result = None
                    try:
                        result_response = await client.get(result_url)
                        if result_response.status_code < 400:
                            result_payload = result_response.json()
                            failure_result = ((result_payload.get("apps") or [{}])[0].get("result") if isinstance(result_payload, dict) else None)
                    except Exception:
                        failure_result = None

                    if failure_result:
                        print(f"Build failure result: {failure_result}")
                        raise Exception(f"Build failed: {failure_result}")

                    raise Exception(f"Build failed for job_id={job_id}")

                await asyncio.sleep(poll_interval_seconds)

            if not build_succeeded:
                raise Exception(f"Timed out waiting for build status for job_id={job_id}")

    except Exception as e:
        error_message = str(e)
        if user:
            await ws_manager.emit(
                user=user,
                payload={
                    "type": "image_generation_event",
                    "status": "failed",
                    "error": error_message,
                },
            )
        raise


async def image_generation(*, payload):
    try:
        await execute_image_gen(
            repo_url=payload["repo_url"],
            branch=payload["branch"],
            token=payload["token"],
            image_name=payload["image_name"],
            image_tag=payload["image_tag"],
            registry=payload["registry"],
            registry_username=payload["registry_username"],
            registry_password=payload["registry_password"],
            user=payload.get("user"),
            contribution_id=payload.get("contribution_id"),
            runtime_name=payload.get("runtime_name"),
            runtime_type=payload.get("runtime_type"),
        )
    except Exception as e:
        print(f"Failed to generate image: {str(e)}")


async def uninstall_helm(agent_name: str, namespace: str):
    helmchart_gen_url = os.getenv("HELMCHART_GEN_URL")
    endpoint = f"{helmchart_gen_url.rstrip('/')}/uninstall"

    release_name = (agent_name or "").replace(" ", "").lower()
    data = {
        "release_name": release_name,
        "namespace": namespace,
    }

    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(endpoint, json=data)

        try:
            response_body = response.json()
            status_message = response_body.get("status_message") if isinstance(response_body, dict) else str(response_body)
        except Exception:
            status_message = response.text

        if response.status_code >= 400:
            return {
                "status_code": response.status_code,
                "status_message": status_message or "Helm chart uninstall failed",
            }

        return {
            "status_code": response.status_code,
            "status_message": status_message or "Helm uninstall successful",
        }
    except Exception as e:
        return {
            "status_code": 500,
            "status_message": str(e),
        }


async def run_deploy_source_code_contribution(*, payload):
    await asyncio.sleep(0)

    app_name = (payload.get("app_name") or "").replace(" ", "").lower()

    configmap_values = payload.get("configmap_values") or {}
    if isinstance(configmap_values, str):
        try:
            configmap_values = json.loads(configmap_values)
        except Exception:
            configmap_values = {}

    secret_name = f"riaimkp/{os.getenv('ENVIRONMENT')}/agent/authentication/{payload.get('agent_id')}"
    configmap_items = list(configmap_values.items())
    configmap_count = len(configmap_items)
    configmap_text = ", ".join([f"{k}=###{k}###" for k, _ in configmap_items])

    if payload.get("has_ui"):
        query = (
            f"Create and deploy helmchart for {app_name} which will be using {payload['image']} "
            f"as image with {payload['regcred_name']} as registry credential having {configmap_count} configmap values {configmap_text} "
            f"my cluster dns is {payload['dns']} with containerport {payload['port']} and my application "
            f"should be accessible at path /{payload['ingress_path']}(/|$)(.*) having 2 ingress annotation "
            f"nginx.ingress.kubernetes.io/rewrite-target: /$2 and kubernetes.io/ingress.class: nginx and tls secret as ingress-ssl-cert "
            f"for namespace {payload['namespace']}"
        )
    else:
        query = (
            f"Create and deploy helmchart for {app_name} which will be using {payload['image']} "
            f"as image with {payload['regcred_name']} as registry credential having {configmap_count} configmap values {configmap_text} "
            f"with containerport {payload['port']} and my application for namespace {payload['namespace']}"
        )

    helmchart_gen_url = os.getenv("HELMCHART_GEN_URL")
    endpoint = f"{helmchart_gen_url.rstrip('/')}/generateordeploy"

    request_body = {
        "query": query,
        "repo": payload.get("repo"),
        "branch": payload.get("branch"),
        "token": payload.get("token"),
        "base_url": payload.get("base_url"),
        "secret_name": secret_name,
        "secret_data": configmap_values,
    }

    async with httpx.AsyncClient(timeout=300.0) as client:
        response = await client.post(endpoint, json=request_body)

        response_body = response.json()
        if isinstance(response_body, dict):
            response_status_code = response_body.get("status_code")
            response_message = response_body.get("data")

        if response_status_code is not None and response_status_code != 200:
            return {
                "route": None,
                "data": response_message,
            }

        if response_status_code == 200:
            service_name = (response_body.get("service_name") if isinstance(response_body, dict) else None) or app_name

            if payload.get("has_ui"):
                route = ("https://" + payload["dns"].lstrip("http://").lstrip("https://").rstrip("/") + "/" + payload["ingress_path"].strip("/"))
            else:
                route = f"http://{service_name}.{payload.get('namespace')}.svc.cluster.local:{payload.get('port')}"

            if payload.get("invoke_path"):
                route += "/" + payload["invoke_path"].strip("/")

            manifest_update_response = await update_data_object_store(
                file_path=f"contribution/agent/{payload['contribution_id']}/manifest/manifest.json",
                file_name="manifest.json",
                updates={
                    "deployment": {
                        "service_endpoint": {
                            "base_url": route,
                            "protocol": "https" if payload.get("has_ui") else "http",
                            "port": payload["port"],
                            "timeout": {
                                "connect_seconds": 0,
                                "read_seconds": 0,
                            },
                            "retry_policy": {
                                "max_attempts": 0,
                                "backoff_multiplier": 0,
                                "initial_delay_seconds": 0,
                            },
                        },
                        "invocation_endpoint": {
                            "type": "rest",
                            "route": route,
                        },
                        "rate_limit": {
                            "requests_per_minute": 0,
                            "requests_per_hour": 0,
                            "requests_per_day": 0,
                            "burst_limit": 0,
                            "throttle_on_exceed": True,
                        },
                        "error_handling": {
                            "retryable_status_codes": [429, 500, 503],
                            "non_retryable_status_codes": [400, 401, 403, 404],
                            "error_mapping": {
                                "400": "NA",
                                "401": "NA",
                                "403": "NA",
                                "404": "NA",
                                "429": "NA",
                                "500": "NA",
                                "503": "NA",
                            },
                        },
                        "health": {
                            "readiness": {
                                "path": "NA",
                                "method": "NA",
                                "initial_delay_seconds": 0,
                                "timeout_seconds": 0,
                                "expected_status_code": 200,
                            },
                            "liveness": {
                                "path": "NA",
                                "method": "NA",
                                "period_seconds": 0,
                                "timeout_seconds": 0,
                                "failure_threshold": 0,
                            },
                        },
                        "hasUI": {
                            "enabled": payload.get("has_ui"),
                            "config": {
                                "authentication": {
                                    "type": "NA",
                                    "required": "NA",
                                    "headerName": "NA",
                                    "prefix": "NA",
                                    "tokenEndpoint": "NA",
                                    "alternativeSchemes": [
                                        {
                                            "type": "NA",
                                            "location": "NA",
                                            "headerName": "NA",
                                        }
                                    ],
                                }
                            },
                        },
                    },
                    "environment": {
                        "provider": "AWS",
                        "endpoint": "NA",
                        "api_key": "NA",
                        "model_deployment": "Bedrock",
                        "api_version": "NA",
                        "configuration": {
                            "temperature": "0.2",
                            "max_tokens": 4000
                        },
                        "vault_reference": secret_name,
                    },
                },
            )

            manifest_payload = json.loads(manifest_update_response["upload_response"][0]["text"])
            manifest_status_code = manifest_payload.get("status_code")

            if manifest_status_code is not None and int(manifest_status_code) >= 400:
                return {
                    "route": None,
                    "data": "Manifest update failed",
                }

        return {
            "route": route,
            "data": response_message,
        }


async def deploy_chart_from_repo(*, payload):
    await asyncio.sleep(0)

    app_name = (payload.get("app_name") or "").replace(" ", "").lower()

    helmchart_gen_url = os.getenv("HELMCHART_GEN_URL")
    endpoint = f"{helmchart_gen_url.rstrip('/')}/clonedeploy"

    request_body = {
        "chart_name": app_name,
        "release_name": app_name,
        "namespace": payload.get("namespace"),
        "repo": payload.get("repo"),
        "branch": payload.get("branch"),
        "token": payload.get("token"),
        "base_url": payload.get("base_url"),
        "secret_name": payload.get("secret_name"),
    }

    request_body = {k: v for k, v in request_body.items() if v is not None}

    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(endpoint, json=request_body)

        response_body = response.json()

        # Success condition
        return response_body.get("status_code") == 200

    except Exception:
        # Any failure (network / parsing / etc.)
        return False