import asyncio
import os
import json
import httpx
from dotenv import load_dotenv
from services.websocketManagerService import ws_manager

if os.path.exists(".env"):
    load_dotenv()

async def execute_image_gen(*, repo_url, branch, token, image_name, image_tag, registry, registry_username, registry_password, user=None):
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

                    result_response.json()

                    if user:
                        await ws_manager.emit(
                            user=user,
                            payload={
                                "type": "image_generation_event",
                                "status": "succeeded",
                                "registry": registry,
                                "image_name": image_name,
                                "image_tag": image_tag,
                            },
                        )
                    build_succeeded = True
                    break

                if status in {"failed", "error", "cancelled"}:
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
        )
    except Exception as e:
        print(f"Failed to generate image: {str(e)}")


async def run_deploy_source_code_contribution(*, payload):
    await asyncio.sleep(0)

    configmap_values = payload.get("configmap_values") or {}
    if isinstance(configmap_values, str):
        try:
            configmap_values = json.loads(configmap_values)
        except Exception:
            configmap_values = {}

    configmap_items = list(configmap_values.items())[:7]
    configmap_text = ", ".join([f"{k}:{v}" for k, v in configmap_items])

    query = (
        f"Create and deploy helmchart for {payload['app_name']} which will be using {payload['image']} "
        f"as image with acr-regcred as registry credential having 7 configmap values {configmap_text},  "
        f"my cluster dns is {payload['dns']} with containerport {payload['port']} and my application "
        f"should be accessible at path {payload['path']} having ingress annotation "
        f"kubernetes.io/ingress.class: nginx for namespace {payload['namespace']}"
    )

    helmchart_gen_url = os.getenv("HELMCHART_GEN_URL")
    endpoint = f"{helmchart_gen_url.rstrip('/')}/generateordeploy"

    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(endpoint, json={"query": query})
        if response.status_code >= 400:
            raise Exception(f"Helm chart generate/deploy failed: {response.text}")

        print(response.text)
